"""Validate scoped explanations and resolve their evidence in the pinned source revision."""

from dataclasses import dataclass

from kn_ontology.anchors.resolve import ArtifactReader, EvidenceResolver
from kn_ontology.anchors.selectors import RecordResolver
from kn_ontology.contracts.anchors import (
    AnchorDiagnostic,
    EvidenceAnchor,
    EvidenceReference,
    RecordSelector,
    reference_id,
)
from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.profiles import (
    DomainProfile,
    LiteralRange,
    ObjectRange,
    ObjectType,
    PropertyType,
    QualifierField,
    Unit,
    profile_ref,
)
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statements import (
    ObjectValue,
    ProducerObject,
    Provenance,
    Qualifier,
    Statement,
    StatementBody,
    Value,
    make_statement,
    sorted_evidence,
)
from kn_ontology.devtools.fl_op.archive import Revision, native_records
from kn_ontology.devtools.fl_op.claims import (
    VOLUME_METRIC,
    Claim,
    Entity,
    FieldPin,
    InputFinding,
    claims,
)
from kn_ontology.keys import version_digest
from kn_ontology.profiles.build import StatementReport, build_statement_set

_SCOPE = ["plan-revision", "scenario", "status"]
PROFILE = DomainProfile(
    namespace="fl-op-plan-explanation",
    version="1.0.0",
    label="Archived fleet planning explanations",
    object_types=[
        ObjectType(name="task", label="Task"),
        ObjectType(name="asset", label="Resource"),
    ],
    properties=[
        PropertyType(
            name="assigned-resource",
            label="Assigned resource",
            subject_types=["task"],
            range=ObjectRange(kind="object", types=["asset"]),
            qualifiers=_SCOPE,
            required_qualifiers=_SCOPE,
        ),
        PropertyType(
            name="resource-status",
            label="Resource condition",
            subject_types=["asset"],
            range=LiteralRange(kind="literal", datatype="string"),
            qualifiers=_SCOPE,
            required_qualifiers=_SCOPE,
        ),
        PropertyType(
            name="corrective-action",
            label="Corrective action",
            subject_types=["task"],
            range=LiteralRange(kind="literal", datatype="string"),
            qualifiers=_SCOPE,
            required_qualifiers=_SCOPE,
        ),
        PropertyType(
            name=VOLUME_METRIC,
            label="Earthwork volume",
            subject_types=["task"],
            range=LiteralRange(kind="literal", datatype="quantity", units=[Unit(symbol="m3")]),
            qualifiers=["observed-at", *_SCOPE],
            required_qualifiers=_SCOPE,
            exclusive=True,
        ),
    ],
    qualifiers=[
        QualifierField(name="observed-at", label="Measurement time"),
        QualifierField(name="plan-revision", label="Plan revision", scope=True),
        QualifierField(name="scenario", label="Scenario", scope=True),
        QualifierField(
            name="status", label="Basis", allowed=["planned", "observed", "recorded"], scope=True
        ),
    ],
)


class ScopedObject(StrictRow):
    object_id: str
    native_id: str
    kind: str
    label: str


@dataclass(frozen=True, slots=True)
class Projection:
    profile: StatementReport
    objects: tuple[ScopedObject, ...]
    anchors: tuple[EvidenceAnchor, ...]
    anchor_diagnostics: tuple[AnchorDiagnostic, ...]
    input_findings: tuple[InputFinding, ...]


def resolver(scenario: str, snapshot: SourceSnapshot, reader: ArtifactReader) -> EvidenceResolver:
    return EvidenceResolver(
        [snapshot],
        reader,
        {"record": RecordResolver(native_records)},
        lambda ref: ref.source_id == f"fl-op:{scenario}",
    )


def _object(scenario: str, entity: Entity) -> ScopedObject:
    key = version_digest([scenario, entity.kind, entity.native_id])
    return ScopedObject(
        object_id=f"fl-op:{entity.kind}/{key}",
        native_id=entity.native_id,
        kind=entity.kind,
        label=entity.label,
    )


def _reference(revision: Revision, pin: FieldPin) -> EvidenceReference:
    source = revision.revision
    manifest = next(row for row in source.artifacts if row.path == pin.artifact)
    return EvidenceReference(
        source_id=source.source_id,
        revision_id=source.revision_id,
        artifact=manifest.path,
        artifact_sha256=manifest.sha256,
        selector=RecordSelector(kind="record", key=pin.key, field=pin.field),
    )


def _statement(
    scenario: str,
    revision: Revision,
    claim: Claim,
    references: list[EvidenceReference],
) -> tuple[Statement, list[ScopedObject]]:
    subject = _object(scenario, claim.subject)
    objects = [subject]
    value: Value
    if isinstance(claim.value, Entity):
        target = _object(scenario, claim.value)
        objects.append(target)
        value = ObjectValue(kind="object", object_id=target.object_id)
    else:
        value = claim.value
    qualifiers = [
        Qualifier(name="plan-revision", value=revision.plan.revision_id),
        Qualifier(name="scenario", value=scenario),
        Qualifier(name="status", value=claim.status),
    ]
    if claim.observed_at is not None:
        qualifiers.insert(0, Qualifier(name="observed-at", value=claim.observed_at))
    return make_statement(
        StatementBody(
            profile=profile_ref(PROFILE),
            subject=subject.object_id,
            property=claim.property,
            value=value,
            qualifiers=qualifiers,
            evidence=references,
            effective=claim.effective,
            recorded_at=claim.recorded_at,
            provenance=Provenance(producer="fl-op", method="archived canonical artifact"),
        )
    ), objects


def _references(revision: Revision, row: Claim) -> list[EvidenceReference]:
    return sorted_evidence([_reference(revision, pin) for pin in row.evidence])


def _admit(
    scenario: str,
    revision: Revision,
    inputs: list[tuple[Claim, list[EvidenceReference]]],
    anchors: dict[str, EvidenceAnchor],
) -> tuple[list[Statement], dict[str, ScopedObject]]:
    statements: list[Statement] = []
    objects: dict[str, ScopedObject] = {}
    for row, refs in inputs:
        if all(reference_id(ref) in anchors for ref in refs):
            statement, subjects = _statement(scenario, revision, row, refs)
            statements.append(statement)
            objects.update((entity.object_id, entity) for entity in subjects)
    return statements, objects


def project(
    revision: Revision,
    scenario: str,
    task_id: str,
    snapshot: SourceSnapshot,
    reader: ArtifactReader,
) -> Projection:
    rows, findings = claims(revision, task_id)
    opener = resolver(scenario, snapshot, reader)
    inputs = [(row, _references(revision, row)) for row in rows]
    opened = opener.resolve_all(ref for _, refs in inputs for ref in refs)
    anchors = {row.reference_id: row for row in opened.evidence.anchors}
    statements, objects = _admit(scenario, revision, inputs, anchors)
    report = build_statement_set(
        PROFILE,
        [
            ProducerObject(object_id=row.object_id, type=row.kind, label=row.label)
            for row in objects.values()
        ],
        statements,
    )
    admitted = {
        reference_id(ref) for row in report.record.statements for ref in row.statement.evidence
    }
    return Projection(
        report,
        tuple(objects[key] for key in sorted(objects)),
        tuple(anchors[key] for key in sorted(admitted)),
        opened.diagnostics,
        tuple(findings),
    )
