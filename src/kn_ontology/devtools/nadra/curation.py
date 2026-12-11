"""The pilot's pinned vocabulary and evidence-based curator decisions."""

from kn_ontology.contracts.anchors import EvidenceReference
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.contracts.profiles import (
    DomainProfile,
    LiteralRange,
    ObjectRange,
    ObjectType,
    PropertyType,
)
from kn_ontology.contracts.statement_set import ReviewDecision, StatementSet, make_identity
from kn_ontology.contracts.statements import Statement
from kn_ontology.devtools.nadra.fixture import FIELD, ORCHARD, TERRACE, TRIAL, SpanKey
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.testing.statements import Claim, bind, decide, lit, obj, producer_object

BASIN = "nadra:mulch-basin"
COLLAR = "nadra:leaf-collar"
NOTCH = "nadra:spill-notch"
OUTLET = "nadra:stone-outlet"
GAUGE = "nadra:flow-gauge"
IDENTITY = make_identity("Mulch basin / leaf collar", [BASIN, COLLAR])
REVIEW_DAY = "2026-04-08"

DOMAIN = DomainProfile(
    namespace="nadra-pilot",
    version="1.0.0",
    label="Orchard irrigation terms",
    object_types=[ObjectType(name="concept", label="Concept")],
    properties=[
        PropertyType(
            name=name,
            label=label,
            subject_types=["concept"],
            range=ObjectRange(kind="object", types=["concept"]),
        )
        for name, label in (("inspect", "Inspect before filling"), ("drains-to", "Drains to"))
    ]
    + [
        PropertyType(
            name=name,
            label=label,
            subject_types=["concept"],
            range=LiteralRange(kind="literal", datatype="string"),
        )
        for name, label in (("runoff-effect", "Runoff effect"), ("bucket-test", "Bucket test"))
    ],
    facets=["inspect", "drains-to", "runoff-effect", "bucket-test"],
)


def statement_set(catalog: PassageCatalog) -> StatementSet:
    refs = {
        (part.source_id, row.key): row.reference
        for part in catalog.partitions
        for row in part.passages
    }
    objects = [
        producer_object(key, "concept", label, [refs[span]])
        for key, label, span in (
            (BASIN, "Mulch basin", (ORCHARD, "definition")),
            (NOTCH, "Spill notch", (ORCHARD, "inspection")),
            (COLLAR, "Leaf collar", (TERRACE, "local-term")),
            (OUTLET, "Stone-lined outlet", (TERRACE, "spillway")),
            (GAUGE, "Flow gauge", (FIELD, "gauge")),
        )
        if span in refs
    ]
    identities = [IDENTITY] if (TERRACE, "local-term") in refs else []
    statements, decisions = _claims(refs)
    decisions.extend(
        decide(row.identity_id, "accepted", REVIEW_DAY, "Compared both published definitions.")
        for row in identities
    )
    result = build_statement_set(
        DOMAIN, objects, statements, identities=identities, decisions=decisions
    )
    if result.diagnostics:
        raise ValueError(f"invalid Nadra fixture statements: {result.diagnostics}")
    return result.record


def _claims(refs: dict[SpanKey, EvidenceReference]) -> tuple[list[Statement], list[ReviewDecision]]:
    statements, decisions = [], []
    for subject, prop, value, span, accepted in (
        (BASIN, "inspect", obj(NOTCH), (ORCHARD, "inspection"), True),
        (COLLAR, "drains-to", obj(OUTLET), (TERRACE, "spillway"), True),
        (BASIN, "runoff-effect", lit("reduced"), (FIELD, "hypothesis"), False),
        (GAUGE, "bucket-test", lit("passed"), (TRIAL, "verification"), True),
    ):
        if span not in refs:
            continue
        statement = bind(
            DOMAIN,
            "nadra-pilot",
            Claim(
                subject,
                prop,
                value,
                [refs[span]],
                method="curator transcription" if accepted else "reported hypothesis",
            ),
        )
        statements.append(statement)
        if accepted:
            decisions.append(
                decide(
                    statement.statement_id,
                    "accepted",
                    REVIEW_DAY if span[0] != TRIAL else "2026-04-09",
                    "Verified the statement against the original passage.",
                )
            )
    return statements, decisions
