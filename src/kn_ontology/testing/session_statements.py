"""Planted session-notes inputs over the planted transcript, with their expected outcomes.

Ana proposes the pulse probe, Ben dissents for the thermal probe, and the decision moves to the
thermal probe, superseding the first choice. Two sessions each keep their own "Pulse probe"
object; accepted exact mappings to one pinned concept group them. A model suggestion re-proposes
the pulse probe and conflicts with the accepted choice. A thermal-probe idea shares its label
with the component, and two people named Ana stay apart after a reviewer rejects merging them.
"""

from kn_ontology.contracts.profiles import DomainProfile, profile_ref
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.contracts.statement_set import make_identity
from kn_ontology.contracts.statements import Statement, StatementBody, make_statement
from kn_ontology.contracts.taxonomy import MappingKind
from kn_ontology.testing.anchors import turn_references
from kn_ontology.testing.profiles import PROBE_CONCEPT, SCHEME_ID
from kn_ontology.testing.statements import (
    Claim,
    PlantedInputs,
    bind,
    chained,
    decide,
    lit,
    obj,
    producer_object,
)

PRODUCER = "ramble"
ANA = "ramble:person/ana"
ANA_K = "ramble:person/ana-k"
BEN = "ramble:person/ben"
PULSE_S1 = "ramble:s1/pulse-probe"
PULSE_S2 = "ramble:s2/pulse-probe"
THERMAL = "ramble:component/thermal-probe"
THERMAL_IDEA = "ramble:idea/thermal-probe"
CHOICE = "ramble:decision/probe-choice"
ALPHA = {"project": "alpha", "session": "s1"}


def session_inputs(profile: DomainProfile, session: SourceRevision) -> PlantedInputs:
    """Every planted session-notes input; ``session`` is the published transcript revision."""
    turns = [turn_references(session, index) for index in range(3)]
    proposal, dissent, decision = (text for text, _ in turns)
    exact: tuple[str, str, MappingKind, str] = (SCHEME_ID, PROBE_CONCEPT, "exactMatch", "accepted")
    objects = [
        producer_object(ANA, "person", "Ana", [proposal]),
        producer_object(ANA_K, "person", "Ana"),
        producer_object(BEN, "person", "Ben", [dissent]),
        producer_object(PULSE_S1, "component", "Pulse probe", [proposal], [exact]),
        producer_object(PULSE_S2, "component", "Pulse probe", [turns[0][1]], [exact]),
        producer_object(
            THERMAL,
            "component",
            "Thermal probe",
            [dissent],
            [(SCHEME_ID, PROBE_CONCEPT, "closeMatch", "accepted")],
        ),
        producer_object(THERMAL_IDEA, "idea", "Thermal probe", [dissent]),
        producer_object(CHOICE, "decision", "Probe choice", [decision]),
    ]
    claims = {
        "first-choice": Claim(
            CHOICE, "chooses", obj(PULSE_S1), [proposal], ALPHA, ("2026-03-01", "2026-03-10")
        ),
        "dissent": Claim(
            BEN,
            "proposes",
            obj(THERMAL),
            [dissent, turns[1][1]],
            {"session": "s1", "stance": "dissent"},
        ),
        "final-choice": Claim(
            CHOICE, "chooses", obj(THERMAL), [decision], ALPHA, ("2026-03-10", None)
        ),
        "model-choice": Claim(
            CHOICE,
            "chooses",
            obj(PULSE_S2),
            [proposal],
            {"project": "alpha"},
            ("2026-03-15", None),
            "model-suggestion",
            "model:planted",
        ),
        "beta-choice": Claim(CHOICE, "chooses", obj(PULSE_S1), [proposal], {"project": "beta"}),
        "beta-same-identity": Claim(
            CHOICE, "chooses", obj(PULSE_S2), [turns[0][1]], {"project": "beta"}
        ),
        "idea-adopted": Claim(
            THERMAL_IDEA, "status", lit("adopted"), [decision], {"project": "alpha"}
        ),
        "idea-dropped": Claim(
            THERMAL_IDEA,
            "status",
            lit("dropped"),
            [dissent],
            {"project": "alpha"},
            None,
            "model-suggestion",
            "model:planted",
        ),
        "budget": Claim(CHOICE, "budget", lit(1200, "EUR"), [decision], {"project": "alpha"}),
        "bad-object-type": Claim(CHOICE, "chooses", obj(ANA), [decision], {"project": "alpha"}),
        "bad-subject-type": Claim(
            THERMAL, "proposes", obj(THERMAL_IDEA), [dissent], {"session": "s1"}
        ),
        "unmappable-status": Claim(
            THERMAL_IDEA, "status", lit("maybe"), [dissent], {"project": "alpha"}
        ),
        "bad-unit": Claim(CHOICE, "budget", lit(1300, "USD"), [decision], {"project": "alpha"}),
        "bad-stance": Claim(
            BEN, "proposes", obj(THERMAL), [dissent], {"session": "s1", "stance": "neutral"}
        ),
        "missing-project": Claim(THERMAL_IDEA, "status", lit("open"), [dissent], {"session": "s1"}),
        "undeclared-qualifier": Claim(
            CHOICE, "chooses", obj(THERMAL), [decision], {"project": "alpha", "mood": "calm"}
        ),
    }
    statements = {name: bind(profile, PRODUCER, claim) for name, claim in claims.items()}
    identities = {
        "label-only-merge": make_identity("Ana", [ANA, ANA_K]),
        "cross-type-merge": make_identity("Thermal probe", [THERMAL, THERMAL_IDEA]),
    }
    key = {name: row.statement_id for name, row in statements.items()}
    late_reversal = decide(
        key["idea-dropped"], "accepted", "2026-03-13T10:00:00+00:00", "late reversal"
    )
    decisions = [
        decide(
            key["first-choice"], "accepted", "2026-03-02T09:00:00+00:00", "Ana's proposal agreed"
        ),
        decide(
            key["dissent"], "accepted", "2026-03-02T09:05:00+00:00", "Ben's objection on record"
        ),
        decide(key["final-choice"], "accepted", "2026-03-10T12:00:00+00:00", "decided in turn 3"),
        decide(
            key["first-choice"],
            "superseded",
            "2026-03-10T12:05:00+00:00",
            "replaced by the thermal probe",
            superseded_by=key["final-choice"],
        ),
        decide(
            key["beta-choice"],
            "accepted",
            "2026-03-11T08:00:00+00:00",
            "beta keeps the pulse probe",
        ),
        decide(
            key["idea-adopted"],
            "accepted",
            "2026-03-10T12:10:00+00:00",
            "adopted with the decision",
        ),
        decide(
            key["idea-dropped"], "rejected", "2026-03-10T12:15:00+00:00", "contradicted by turn 3"
        ),
        decide(
            identities["label-only-merge"].identity_id,
            "rejected",
            "2026-03-12T10:00:00+00:00",
            "two different people named Ana",
        ),
        # A rejected statement cannot be accepted later: the decision is refused, not applied.
        late_reversal,
    ]
    decisions = chained(decisions)
    late_reversal = decisions[-1]
    refused = {name: _code(name) for name in claims if _code(name)}
    return PlantedInputs(
        profile=profile,
        objects=[*objects, _malformed_object(), producer_object("ramble:robot/r2", "robot", "R2")],
        statements={**statements, "foreign-profile": _foreign(profile, statements["budget"])},
        identities=identities,
        decisions=decisions,
        expected={
            "first-choice": "superseded",
            "dissent": "accepted",
            "final-choice": "accepted",
            "model-choice": "proposed",
            "beta-choice": "accepted",
            "beta-same-identity": "proposed",
            "idea-adopted": "accepted",
            "idea-dropped": "rejected",
            "budget": "proposed",
            "foreign-profile": "profile-mismatch",
            "label-only-merge": "rejected",
            "cross-type-merge": "identity-type",
            **refused,
        },
        conflicts=[("final-choice", "model-choice")],
        findings=[
            ("shared-label", ANA),
            ("shared-label", THERMAL),
            ("unsafe-identity", THERMAL),
            ("unknown-object-type", "ramble:robot/r2"),
            ("malformed", "ramble:person/nobody"),
            ("invalid-decision", late_reversal.decision_id),
        ],
    )


_REFUSALS = {
    "bad-object-type": "object-type",
    "bad-subject-type": "subject-type",
    "unmappable-status": "value-not-allowed",
    "bad-unit": "unit",
    "bad-stance": "qualifier-value",
    "missing-project": "missing-qualifier",
    "undeclared-qualifier": "undeclared-qualifier",
}


def _code(name: str) -> str:
    return _REFUSALS.get(name, "")


def _malformed_object() -> dict[str, object]:
    return {"object_id": "ramble:person/nobody", "type": "person"}


def _foreign(profile: DomainProfile, row: Statement) -> Statement:
    """A statement that names another version of the profile."""
    other = profile_ref(profile).model_copy(update={"version": "2.0.0"})
    payload = row.model_dump(mode="json", exclude={"statement_id"})
    body = StatementBody.model_validate({**payload, "profile": other.model_dump(mode="json")})
    return make_statement(body)
