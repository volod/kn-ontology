"""Planted coverage expectations and independently declared curator labels."""

from dataclasses import replace

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.coverage import (
    ConceptRule,
    CoverageProfile,
    CoverageScope,
    Expectation,
    IdentityRule,
    PassageRule,
    RelationRule,
    Rule,
    Status,
)
from kn_ontology.contracts.passages import PassageCatalog, PassageSpec, SourcePassages
from kn_ontology.contracts.profiles import profile_ref
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statement_set import ReviewDecision, StatementSet, make_identity
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.profiles.review import log_head
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.testing.knowledge_maps import (
    PREREQUISITE,
    PULSE_OBJECT,
    SETUP,
    THERMAL_OBJECT,
    WARNING,
    MapFixture,
)
from kn_ontology.testing.passages import planted_passages
from kn_ontology.testing.statements import Claim, bind, chained, decide, lit, obj

VERIFIED = "planted:verification"
UNREADABLE = "planted:unreadable"
_VERIFIED_TEXT = "A second inspection verified the calibration."
_ARTIFACT = "verification.txt"
SCOPE = CoverageScope(scope_id="planted:instrument-audience", tags=("instruments",))

INITIAL: dict[str, Status] = {
    "calibration": "missing",
    "detector": "covered",
    "same-probe": "covered",
    "prerequisite": "covered",
    "status": "conflicting",
    "warning-status": "weak",
    "ambiguous": "unresolved-identity",
    "off-topic": "out-of-scope",
    "exact-phrase": "covered",
    "nearby-phrase": "weak",
}
LATER: dict[str, Status] = {**INITIAL, "calibration": "covered"}
UNREADABLE_LABELS: dict[str, Status] = {**INITIAL, "calibration": "unknown-input"}


def profile(fixture: MapFixture) -> CoverageProfile:
    def ask(
        key: str,
        question: str,
        why: str,
        rule: Rule,
        *,
        tags: tuple[str, ...] = (),
        relevance: int = 0,
    ) -> Expectation:
        return Expectation(
            expectation_id=key,
            question=question,
            rationale=why,
            criterion=rule,
            required_tags=tags,
            relevance=relevance,
        )

    return CoverageProfile(
        namespace="instrument-coverage",
        version="1.0.0",
        domain=profile_ref(fixture.profile),
        expectations=(
            ask(
                "calibration",
                "Has calibration been verified?",
                "Verification gates instrument use.",
                RelationRule(
                    kind="relation", subject=SETUP, property="status", value=lit("verified")
                ),
                relevance=5,
            ),
            ask(
                "detector",
                "Is the pulse probe documented?",
                "Operators need a grounding passage.",
                ConceptRule(kind="concept", object_id=PULSE_OBJECT),
            ),
            ask(
                "same-probe",
                "Do both sources refer to the same probe?",
                "Avoid duplicate inventory.",
                IdentityRule(kind="identity", members=(PULSE_OBJECT, THERMAL_OBJECT)),
            ),
            ask(
                "prerequisite",
                "Does the thermal probe require calibration?",
                "Check setup order.",
                RelationRule(
                    kind="relation", subject=THERMAL_OBJECT, property=PREREQUISITE, value=obj(SETUP)
                ),
            ),
            ask(
                "status",
                "What is the probe's status?",
                "Disagreement needs review.",
                RelationRule(kind="relation", subject=PULSE_OBJECT, property="status"),
                relevance=5,
            ),
            ask(
                "warning-status",
                "Has the warning been acknowledged?",
                "Triage pending warnings.",
                RelationRule(kind="relation", subject=WARNING, property="status"),
            ),
            ask(
                "ambiguous",
                "Do the warning and calibration refer to one record?",
                "The proposed cross-source identification needs evidence.",
                IdentityRule(kind="identity", members=(WARNING, SETUP)),
            ),
            ask(
                "off-topic",
                "Does the corpus give a harvest date?",
                "Applies to orchard records.",
                PassageRule(kind="passage", query="harvest date"),
                tags=("orchard",),
                relevance=10,
            ),
            ask(
                "exact-phrase",
                "Is the startup drift documented?",
                "Confirm the failure mode.",
                PassageRule(kind="passage", query="drifts at startup"),
            ),
            ask(
                "nearby-phrase",
                "Is a late warning documented?",
                "Clarify the warning timing.",
                PassageRule(kind="passage", query="late warning"),
            ),
        ),
    )


def publish_later(fixture: MapFixture) -> SourceSnapshot:
    citations = {row.source_id: row.citation for row in fixture.snapshot.sources}
    sources = [
        replace(row, citation=citations[row.source_id]) for row in planted_passages().documents
    ]
    sources.extend(
        (
            SourceInput(VERIFIED, (SourceArtifact(_ARTIFACT, _VERIFIED_TEXT.encode("ascii")),)),
            SourceInput(UNREADABLE, (SourceArtifact(_ARTIFACT, bytes([255])),)),
        )
    )
    return fixture.publisher.publish(fixture.snapshot.collection, sources)


def include_source(snapshot: SourceSnapshot, source_id: str) -> SourcePassages:
    source = next(row for row in snapshot.sources if row.source_id == source_id)
    length = len(_VERIFIED_TEXT) if source_id == VERIFIED else 1
    return SourcePassages(
        source_id=source_id,
        revision_id=source.revision_id,
        passages=(
            PassageSpec(
                document_id="verification",
                key="result",
                ordinal=0,
                language="en",
                artifact=_ARTIFACT,
                selector=TextSelector(kind="text", char_start=0, char_end=length),
            ),
        ),
    )


def record(
    fixture: MapFixture, catalog: PassageCatalog, *, include_hidden: bool = True
) -> StatementSet:
    initial = fixture.record(include_hidden=include_hidden)
    warning_ref = next(row.evidence for row in initial.objects if row.object_id == WARNING)
    statements = [
        *(row.statement for row in initial.statements),
        bind(
            fixture.profile, "planted", Claim(WARNING, "status", lit("acknowledged"), warning_ref)
        ),
    ]
    new: list[ReviewDecision] = []
    for part in catalog.partitions:
        if part.source_id == VERIFIED:
            statement = bind(
                fixture.profile,
                "planted",
                Claim(SETUP, "status", lit("verified"), [part.passages[0].reference]),
            )
            statements.append(statement)
            new.append(
                decide(statement.statement_id, "accepted", "2026-04-04", "Checked inspection notes")
            )
    report = build_statement_set(
        fixture.profile,
        initial.objects,
        statements,
        identities=[
            *(row.identity for row in initial.identities),
            make_identity("Possible calibration warning match", [WARNING, SETUP]),
        ],
        decisions=[*initial.decisions, *chained(new, after=log_head(initial.decisions))],
    )
    if report.diagnostics:
        raise ValueError(f"Fixture has statement diagnostics: {report.diagnostics}")
    return report.record


def prepare_cases(
    fixture: MapFixture,
) -> tuple[dict[str, SourceSnapshot], dict[str, PassageCatalog]]:
    """Prepare the scopes, including a separate unreadable input control."""
    later = publish_later(fixture)
    catalogs = {
        "initial": fixture.catalog,
        "later": build_passage_catalog(
            later,
            fixture.publisher,
            [*fixture.scope, include_source(later, VERIFIED)],
            completeness="complete",
            reuse=fixture.catalog,
        ),
        "unreadable": build_passage_catalog(
            later,
            fixture.publisher,
            [*fixture.scope, include_source(later, UNREADABLE)],
            completeness="complete",
            reuse=fixture.catalog,
        ),
        "partial": build_passage_catalog(
            fixture.snapshot,
            fixture.publisher,
            fixture.scope,
            completeness="partial",
            reuse=fixture.catalog,
        ),
    }
    return {
        "initial": fixture.snapshot,
        "later": later,
        "unreadable": later,
        "partial": fixture.snapshot,
    }, catalogs
