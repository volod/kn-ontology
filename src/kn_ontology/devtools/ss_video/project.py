"""Project archived producer rows through exact media anchors and a domain profile."""

from dataclasses import dataclass
from fractions import Fraction
from math import lcm

from kn_ontology.anchors.resolve import AnchorTarget, ArtifactReader, EvidenceResolver
from kn_ontology.anchors.selectors import MediaResolver, MediaStream, RecordResolver
from kn_ontology.contracts.anchors import (
    AnchorDiagnostic,
    EvidenceAnchor,
    EvidenceReference,
    MediaEvidence,
    MediaSelector,
    RecordSelector,
    Timebase,
)
from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.profiles import (
    DomainProfile,
    LiteralRange,
    ObjectRange,
    ObjectType,
    PropertyType,
    QualifierField,
    profile_ref,
)
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot
from kn_ontology.contracts.statement_set import ReviewDecision, make_decision
from kn_ontology.contracts.statements import (
    LiteralValue,
    ObjectValue,
    ProducerObject,
    Provenance,
    Qualifier,
    Statement,
    StatementBody,
    make_statement,
    sorted_evidence,
)
from kn_ontology.devtools.ss_video.archive import CLIP, Archive, native_records
from kn_ontology.devtools.ss_video.claims import Candidate, RefusedRow, candidates
from kn_ontology.keys import version_digest
from kn_ontology.profiles.build import StatementReport, accepted_statements, build_statement_set
from kn_ontology.testing.statements import chained

_SCOPE = ["coordinate-frame", "mission", "stream"]
PROFILE = DomainProfile(
    namespace="ss-video-timeline",
    version="1.0.0",
    label="Archived video observations",
    object_types=[
        ObjectType(name="track", label="Track"),
        ObjectType(name="region", label="Region"),
    ],
    properties=[
        PropertyType(
            name="entered-region",
            label="Entered region",
            subject_types=["track"],
            range=ObjectRange(kind="object", types=["region"]),
            qualifiers=_SCOPE,
            required_qualifiers=_SCOPE,
        ),
        PropertyType(
            name="proposed-action",
            label="Proposed action",
            subject_types=["track"],
            range=LiteralRange(kind="literal", datatype="string", allowed=["picked_up"]),
            qualifiers=_SCOPE,
            required_qualifiers=_SCOPE,
        ),
    ],
    qualifiers=[QualifierField(name=name, label=name, scope=True) for name in _SCOPE],
)


class VerifiedObservation(StrictRow):
    statement_id: str
    relation: str
    scoped_track_id: str
    producer_track_id: str
    producer_event_id: str
    media: EvidenceReference
    seek: MediaEvidence
    producer_record: EvidenceReference


@dataclass(frozen=True, slots=True)
class Projection:
    statements: StatementReport
    verified: tuple[VerifiedObservation, ...]
    refusals: tuple[RefusedRow, ...]
    anchor_diagnostics: tuple[AnchorDiagnostic, ...]


def resolver(
    archive: Archive, snapshot: SourceSnapshot, reader: ArtifactReader
) -> EvidenceResolver:
    binding = archive.binding

    def streams(target: AnchorTarget) -> dict[str, MediaStream]:
        if target.reference.artifact != CLIP:
            return {}
        return {binding.stream: MediaStream(binding.timebase, binding.duration)}

    return EvidenceResolver(
        [snapshot],
        reader,
        {"media": MediaResolver(streams), "record": RecordResolver(native_records)},
        lambda ref: ref.source_id == binding.source_id,
    )


def _reference(
    source: SourceRevision, path: str, selector: MediaSelector | RecordSelector
) -> EvidenceReference:
    artifact = next(row for row in source.artifacts if row.path == path)
    return EvidenceReference(
        source_id=source.source_id,
        revision_id=source.revision_id,
        artifact=path,
        artifact_sha256=artifact.sha256,
        selector=selector,
    )


def _references(
    archive: Archive, source: SourceRevision, row: Candidate
) -> tuple[EvidenceReference, EvidenceReference]:
    start, end = Fraction(row.start), Fraction(row.end)
    scale = lcm(start.denominator, end.denominator)
    return (
        _reference(
            source,
            CLIP,
            MediaSelector(
                kind="media",
                stream=archive.binding.stream,
                timebase=Timebase(numerator=1, denominator=scale),
                start=int(start * scale),
                end=int(end * scale),
            ),
        ),
        _reference(source, row.artifact, RecordSelector(kind="record", key=row.producer_id)),
    )


def _entity(
    archive: Archive, source: SourceRevision, kind: str, raw_id: str, label: str
) -> ProducerObject:
    binding = archive.binding
    key = version_digest(
        [source.source_id, source.revision_id, binding.mission_id, binding.stream, raw_id]
    )
    return ProducerObject(object_id=f"ss-video:{kind}/{key}", type=kind, label=label)


def _claim(
    archive: Archive,
    source: SourceRevision,
    row: Candidate,
    references: tuple[EvidenceReference, EvidenceReference],
) -> tuple[Statement, list[ProducerObject]]:
    track = _entity(archive, source, "track", row.track_id, archive.tracks[row.track_id])
    region = row.region
    objects = [track]
    if region is None:
        prop = "proposed-action"
        value: ObjectValue | LiteralValue = LiteralValue(kind="literal", value="picked_up")
    else:
        target = _entity(archive, source, "region", region.node_id, region.label)
        objects.append(target)
        prop = "entered-region"
        value = ObjectValue(kind="object", object_id=target.object_id)
    qualifiers = [
        Qualifier(name="coordinate-frame", value=archive.timeline.coordinate_frame.name),
        Qualifier(name="mission", value=archive.binding.mission_id),
        Qualifier(name="stream", value=archive.binding.stream),
    ]
    method = "imported strict verifier result" if row.verified else "imported unresolved proposal"
    return make_statement(
        StatementBody(
            profile=profile_ref(PROFILE),
            subject=track.object_id,
            property=prop,
            value=value,
            qualifiers=qualifiers,
            evidence=sorted_evidence(list(references)),
            provenance=Provenance(producer="ss-video", method=method),
        )
    ), objects


def project(archive: Archive, snapshot: SourceSnapshot, reader: ArtifactReader) -> Projection:
    source = archive.revision
    opener = resolver(archive, snapshot, reader)
    rows, refusals = candidates(archive)
    objects: dict[str, ProducerObject] = {}
    statements: list[Statement] = []
    decisions: list[ReviewDecision] = []
    diagnostics: list[AnchorDiagnostic] = []
    verified: dict[str, VerifiedObservation] = {}
    for row in rows:
        try:
            media, native = _references(archive, source, row)
        except ValueError:
            refusals.append(RefusedRow(row.artifact, row.producer_id, "invalid-interval"))
            continue
        resolved_media, resolved_native = opener.resolve(media), opener.resolve(native)
        if isinstance(resolved_media, AnchorDiagnostic) or isinstance(
            resolved_native, AnchorDiagnostic
        ):
            diagnostics.extend(
                result
                for result in (resolved_media, resolved_native)
                if isinstance(result, AnchorDiagnostic)
            )
            continue
        assert isinstance(resolved_media.evidence, MediaEvidence)
        statement, entities = _claim(archive, source, row, (media, native))
        objects.update((entity.object_id, entity) for entity in entities)
        statements.append(statement)
        if row.verified:
            decisions.append(_decision(archive, statement))
            verified[statement.statement_id] = _verified_row(row, statement, resolved_media, native)
    review = build_statement_set(
        PROFILE, objects.values(), statements, decisions=chained(decisions)
    )
    admitted = (verified[row.statement_id] for row in accepted_statements(review.record))
    timeline = sorted(
        admitted, key=lambda row: (row.seek.start, row.seek.end, row.producer_event_id)
    )
    return Projection(
        review,
        tuple(timeline),
        tuple(refusals),
        tuple(diagnostics),
    )


def _decision(archive: Archive, statement: Statement) -> ReviewDecision:
    return make_decision(
        statement.statement_id,
        "accepted",
        reviewer="ss-video:strict-verifier",
        decided_at=archive.manifest.created_at,
        reason="Accepted in the archived strict verifier timeline",
    )


def _verified_row(
    row: Candidate, statement: Statement, resolved: EvidenceAnchor, native: EvidenceReference
) -> VerifiedObservation:
    assert isinstance(resolved.evidence, MediaEvidence)
    return VerifiedObservation(
        statement_id=statement.statement_id,
        relation=statement.property,
        scoped_track_id=statement.subject,
        producer_track_id=row.track_id,
        producer_event_id=row.producer_id,
        media=resolved.reference,
        seek=resolved.evidence,
        producer_record=native,
    )
