"""A mixed-language synthetic corpus with reviewed relations and two kinds of withheld evidence."""

from dataclasses import dataclass, replace
from pathlib import Path

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.passages import PassageCatalog, SourcePassages
from kn_ontology.contracts.profiles import (
    DomainProfile,
    LiteralRange,
    ObjectRange,
    ObjectType,
    PropertyType,
    QualifierField,
)
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statement_set import ReviewDecision, StatementSet, make_identity
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.passages import (
    NOTES,
    PULSE,
    THERMAL,
    WITHHELD,
    planted_passages,
    reverse_documents,
    reverse_scope,
    withheld_span,
)
from kn_ontology.testing.snapshots import PLANTED_COLLECTION
from kn_ontology.testing.statements import Claim, bind, chained, decide, lit, obj, producer_object

PULSE_OBJECT = "planted:pulse-probe"
THERMAL_OBJECT = "planted:thermal-probe"
SETUP = "planted:calibration"
WARNING = "planted:warning"
RESTRICTED_OBJECT = "planted:restricted-object"
HIDDEN_GROUP = "Confidential alignment"
HIDDEN_PROJECT = "Confidential project"
CITATION = "Planted, Instrument Notes (2026)"
SECRET_CITATION = "Restricted title (2026)"
INSTRUMENTS = "instruments"
FIELDWORK = "fieldwork"
PREREQUISITE = "prerequisite"
PROJECT = "qualifier:project"
STATUS = "property:status"
PRODUCER = "planted"
_REVIEWED_ON = "2026-04-01"


@dataclass(frozen=True, slots=True)
class MapFixture:
    snapshot: SourceSnapshot
    publisher: LocalSnapshotPublisher
    scope: list[SourcePassages]
    catalog: PassageCatalog
    wider: PassageCatalog
    profile: DomainProfile

    def record(
        self, *, include_hidden: bool = True, accept_cycle: bool = True, reverse: bool = False
    ) -> StatementSet:
        return _record(self.profile, self.wider, include_hidden, accept_cycle, reverse)


def planted_maps(root: Path, *, reverse: bool = False) -> MapFixture:
    fixture = planted_passages()
    store = LocalSnapshotPublisher(root)
    documents = [
        replace(row, citation={PULSE: CITATION, WITHHELD: SECRET_CITATION}.get(row.source_id))
        for row in fixture.documents
    ]
    snapshot = store.publish(
        PLANTED_COLLECTION, reverse_documents(documents) if reverse else documents
    )
    allowed = fixture.scope(snapshot)
    withheld_book = next(row for row in snapshot.sources if row.source_id == WITHHELD)
    pulse = withheld_span(snapshot, fixture)
    template = pulse.passages[-1]
    data = store.artifact(withheld_book, template.artifact).decode("utf-8").rstrip()
    secret = template.model_copy(
        update={
            "selector": TextSelector(
                kind="text", char_start=data.index("Sensor"), char_end=len(data)
            ),
        }
    )
    broad = [
        *(row for row in allowed if row.source_id != PULSE),
        pulse,
        SourcePassages(
            source_id=WITHHELD,
            revision_id=withheld_book.revision_id,
            passages=(secret,),
        ),
    ]
    return MapFixture(
        snapshot,
        store,
        allowed,
        build_passage_catalog(
            snapshot, store, reverse_scope(allowed) if reverse else allowed, completeness="complete"
        ),
        build_passage_catalog(
            snapshot, store, reverse_scope(broad) if reverse else broad, completeness="complete"
        ),
        _profile(),
    )


def _profile() -> DomainProfile:
    return DomainProfile(
        namespace="instrument-notes",
        version="1.0.0",
        label="Instrument notes",
        object_types=[ObjectType(name="concept", label="Concept")],
        properties=[
            PropertyType(
                name=PREREQUISITE,
                label="Prerequisite",
                subject_types=["concept"],
                range=ObjectRange(kind="object", types=["concept"]),
                qualifiers=["project"],
            ),
            PropertyType(
                name="status",
                label="Status",
                subject_types=["concept"],
                range=LiteralRange(kind="literal", datatype="string"),
                qualifiers=["project"],
                exclusive=True,
            ),
        ],
        qualifiers=[QualifierField(name="project", label="Project", scope=True)],
        facets=[PREREQUISITE, "status", "project"],
    )


def _record(
    profile: DomainProfile,
    catalog: PassageCatalog,
    include_hidden: bool,
    accept_cycle: bool,
    reverse: bool,
) -> StatementSet:
    refs = {(row.reference.source_id, row.key): row.reference for row in catalog.passages()}
    pulse, thermal = refs[PULSE, "intro"], refs[THERMAL, "intro"]
    setting, warning = refs[PULSE, "setting"], refs[NOTES, "warning"]
    objects = [
        producer_object(PULSE_OBJECT, "concept", "Pulse probe", [pulse]),
        producer_object(THERMAL_OBJECT, "concept", "Thermal probe", [thermal]),
        producer_object(SETUP, "concept", "Calibration", [setting]),
        producer_object(WARNING, "concept", "Field warning", [warning]),
    ]
    identities = [make_identity("Detector", [PULSE_OBJECT, THERMAL_OBJECT])]
    claims = [
        Claim(PULSE_OBJECT, PREREQUISITE, obj(SETUP), [pulse], {"project": INSTRUMENTS}),
        Claim(SETUP, PREREQUISITE, obj(WARNING), [setting], {"project": INSTRUMENTS}),
        Claim(WARNING, PREREQUISITE, obj(THERMAL_OBJECT), [warning], {"project": FIELDWORK}),
        Claim(PULSE_OBJECT, "status", lit("open"), [pulse], {"project": INSTRUMENTS}),
        Claim(
            THERMAL_OBJECT,
            "status",
            lit("dropped"),
            [thermal],
            {"project": INSTRUMENTS},
            method="model inference",
            agent="planted-model",
        ),
    ]
    accepted = {0, 1, 3}
    if accept_cycle:
        accepted.add(2)
    supersession = []
    if include_hidden:
        source, span = refs[WITHHELD, "restricted"], refs[PULSE, "restricted"]
        objects.append(
            producer_object(RESTRICTED_OBJECT, "concept", "Confidential object", [source])
        )
        identities.append(make_identity(HIDDEN_GROUP, [WARNING, RESTRICTED_OBJECT]))
        claims.extend(
            (
                Claim(
                    SETUP, PREREQUISITE, obj(WARNING), [pulse, span], {"project": HIDDEN_PROJECT}
                ),
                Claim(SETUP, "status", lit("legacy"), [setting], {"project": HIDDEN_PROJECT}),
                Claim(SETUP, "status", lit("confidential"), [source], {"project": HIDDEN_PROJECT}),
            )
        )
        accepted.update({5, 6, 7})
        old, new = (bind(profile, PRODUCER, row).statement_id for row in claims[-2:])
        supersession.append(
            decide(old, "superseded", "2026-04-02", HIDDEN_GROUP, superseded_by=new)
        )
    statements = [bind(profile, PRODUCER, claim) for claim in claims]
    # Hidden material is reviewed after everything visible, so an audience's log is a prefix.
    hidden = {5, 6, 7} & accepted
    decisions = [
        *(_accept(statements[index].statement_id) for index in sorted(accepted - hidden)),
        *(_accept_identity(row.identity_id) for row in identities if row.label != HIDDEN_GROUP),
        *(_accept(statements[index].statement_id) for index in sorted(hidden)),
        *(_accept_identity(row.identity_id) for row in identities if row.label == HIDDEN_GROUP),
        *supersession,
    ]
    order = reversed if reverse else iter
    report = build_statement_set(
        profile,
        order(objects),
        order(statements),
        identities=order(identities),
        decisions=order(chained(decisions)),
    )
    if report.diagnostics:
        raise AssertionError(report.diagnostics)
    return report.record


def _accept(statement_id: str) -> ReviewDecision:
    return decide(statement_id, "accepted", _REVIEWED_ON, "Checked the citation")


def _accept_identity(identity_id: str) -> ReviewDecision:
    return decide(identity_id, "accepted", _REVIEWED_ON, "Compared original passages")
