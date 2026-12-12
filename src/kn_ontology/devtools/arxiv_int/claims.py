"""Trial statements over one rendition, each anchored to an exact quote in the extracted text.

arxiv-int does not yet publish facts, so the trial declares three readings from the fixture
report. Each must occur exactly once in the rendition's text to be anchored.
"""

from dataclasses import dataclass

from kn_ontology.contracts.anchors import EvidenceReference
from kn_ontology.contracts.profiles import (
    DomainProfile,
    LiteralRange,
    ObjectType,
    PropertyType,
    QualifierField,
    Unit,
    profile_ref,
)
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.contracts.statements import (
    LiteralValue,
    ProducerObject,
    Provenance,
    Qualifier,
    Statement,
    StatementBody,
    TimeInterval,
    make_statement,
)
from kn_ontology.devtools.arxiv_int.native import Rendition
from kn_ontology.devtools.arxiv_int.project import page_locators, text_reference
from kn_ontology.profiles.build import StatementReport, build_statement_set

EQUIPMENT = "arxiv-int:equipment/pump-p7"
BEARING_TEMPERATURE = "bearing-temperature"
VIBRATION = "vibration-velocity"
_POSITION = ["position"]
PROFILE = DomainProfile(
    namespace="arxiv-int-inspection",
    version="1.0.0",
    label="Archived equipment inspection readings",
    object_types=[ObjectType(name="equipment", label="Equipment")],
    properties=[
        PropertyType(
            name=BEARING_TEMPERATURE,
            label="Bearing temperature",
            subject_types=["equipment"],
            range=LiteralRange(kind="literal", datatype="quantity", units=[Unit(symbol="degC")]),
            qualifiers=_POSITION,
            required_qualifiers=_POSITION,
        ),
        PropertyType(
            name=VIBRATION,
            label="Vibration velocity",
            subject_types=["equipment"],
            range=LiteralRange(kind="literal", datatype="quantity", units=[Unit(symbol="mm/s")]),
            qualifiers=_POSITION,
            required_qualifiers=_POSITION,
        ),
    ],
    qualifiers=[
        QualifierField(
            name="position", label="Measurement position", allowed=["drive-end", "non-drive-end"]
        )
    ],
)
INSPECTED = TimeInterval(start="2026-03-02", end="2026-03-03")


@dataclass(frozen=True, slots=True)
class Claim:
    property: str
    position: str
    value: int | float
    unit: str
    quote: str


CLAIMS = (
    Claim(BEARING_TEMPERATURE, "drive-end", 71, "degC", "drive-end bearing ran at 71\u00a0\u00b0C"),
    Claim(
        BEARING_TEMPERATURE,
        "non-drive-end",
        58,
        "degC",
        "non-drive-end bearing ran at 58\u00a0\u00b0C",
    ),
    Claim(VIBRATION, "drive-end", 4.2, "mm/s", "drive end measured 4.2 mm/s"),
)


@dataclass(frozen=True, slots=True)
class Anchored:
    """The statements whose quotes anchor, and the quotes that do not occur exactly once."""

    report: StatementReport
    unanchored: tuple[str, ...]


def quote_reference(
    rendition: Rendition, revision: SourceRevision, quote: str
) -> EvidenceReference | None:
    start = rendition.text.find(quote)
    if start < 0 or rendition.text.find(quote, start + 1) >= 0:
        return None
    end = start + len(quote)
    locators = page_locators(rendition, start)
    return text_reference(revision, rendition.text_path, start, end, locators)


def statement(claim: Claim, rendition: Rendition, reference: EvidenceReference) -> Statement:
    return make_statement(
        StatementBody(
            profile=profile_ref(PROFILE),
            subject=EQUIPMENT,
            property=claim.property,
            value=LiteralValue(kind="literal", value=claim.value, unit=claim.unit),
            qualifiers=[Qualifier(name="position", value=claim.position)],
            event_time=INSPECTED,
            evidence=[reference],
            provenance=Provenance(
                producer="arxiv-int",
                method=f"trial reading in {rendition.pin.extractor} rendition",
                agent=rendition.pin.tool_version,
            ),
        )
    )


def anchored_statements(
    rendition: Rendition,
    revision: SourceRevision,
    claims: tuple[Claim, ...] = CLAIMS,
) -> Anchored:
    statements, unanchored = [], []
    for claim in claims:
        reference = quote_reference(rendition, revision, claim.quote)
        if reference is None:
            unanchored.append(claim.quote)
        else:
            statements.append(statement(claim, rendition, reference))
    equipment = ProducerObject(object_id=EQUIPMENT, type="equipment", label="Pump P-7")
    report = build_statement_set(PROFILE, [equipment], statements)
    return Anchored(report, tuple(unanchored))
