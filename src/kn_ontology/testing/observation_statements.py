"""Planted field-ops inputs over the planted plan records, with their expected outcomes.

Task 2's observed hours arrive as 2.5 h and as 150 min, which agree in the base unit, and as a
4 h model estimate, which conflicts with both. Planned hours and another scenario are disjoint
scopes. A plan revision supersedes the planned hours. Task 1 moves from the excavator to the
truck on 8 April, which is no conflict, while a crew assignment overlapping both is.
"""

from kn_ontology.contracts.anchors import EvidenceReference, RecordSelector
from kn_ontology.contracts.profiles import DomainProfile
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.testing.anchors import RECORDS, artifact_reference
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

PRODUCER = "fleet"
TASK_1 = "fieldops:task/task-1"
TASK_2 = "fieldops:task/task-2"
TASK_9 = "fieldops:task/task-9"
EXCAVATOR = "fieldops:resource/excavator"
TRUCK = "fieldops:resource/truck"
CREW = "fieldops:resource/crew"
PLANNED = {"scenario": "base", "status": "planned"}
OBSERVED = {"scenario": "base", "status": "observed"}
_REFUSALS = {
    "bad-unit": "unit",
    "hours-as-text": "datatype",
    "bad-status": "qualifier-value",
    "undeclared-weather": "undeclared-qualifier",
    "missing-scenario": "missing-qualifier",
    "assigned-to-task": "object-type",
    "hours-of-resource": "subject-type",
    "unknown-property": "unknown-property",
    "unknown-task": "unknown-object",
}


def observation_inputs(
    profile: DomainProfile, plan: SourceRevision, foreign: DomainProfile
) -> PlantedInputs:
    """Every planted field-ops input; ``plan`` is the published plan revision."""

    def record(key: str, name: str | None = None) -> list[EvidenceReference]:
        selector = RecordSelector(kind="record", key=key, field=name)
        return [artifact_reference(plan, RECORDS, selector)]

    objects = [
        producer_object(TASK_1, "task", "Excavate trench", record("task-1")),
        producer_object(TASK_2, "task", "Haul spoil", record("task-2")),
        producer_object(EXCAVATOR, "machine", "Excavator", record("task-1", "resource")),
        producer_object(TRUCK, "machine", "Truck", record("task-2", "resource")),
        producer_object(CREW, "resource", "Crew"),
    ]
    hours1, hours2 = record("task-1", "hours"), record("task-2", "hours")
    claims = {
        "planned-hours-1": Claim(TASK_1, "hours", lit(6, "h"), hours1, PLANNED),
        "observed-hours": Claim(TASK_2, "hours", lit(2.5, "h"), hours2, OBSERVED),
        "observed-minutes": Claim(
            TASK_2, "hours", lit(150, "min"), record("task-2"), OBSERVED, None, "timesheet"
        ),
        "model-estimate": Claim(
            TASK_2, "hours", lit(4, "h"), hours2, OBSERVED, None, "model-estimate", "model:est"
        ),
        "storm-scenario": Claim(
            TASK_2, "hours", lit(4, "h"), hours2, {**OBSERVED, "scenario": "storm"}
        ),
        "planned-hours-r1": Claim(
            TASK_2, "hours", lit(3, "h"), hours2, {**PLANNED, "revision": "r1"}
        ),
        "planned-hours-r2": Claim(
            TASK_2, "hours", lit(3.5, "h"), hours2, {**PLANNED, "revision": "r2"}
        ),
        "excavator-week": Claim(
            TASK_1,
            "assigned",
            obj(EXCAVATOR),
            record("task-1", "resource"),
            PLANNED,
            ("2026-04-01", "2026-04-08"),
        ),
        "truck-after": Claim(
            TASK_1,
            "assigned",
            obj(TRUCK),
            record("task-1", "resource"),
            PLANNED,
            ("2026-04-08T00:00:00+00:00", None),
        ),
        "crew-overlap": Claim(
            TASK_1,
            "assigned",
            obj(CREW),
            record("task-1"),
            PLANNED,
            ("2026-04-05", "2026-04-09"),
        ),
        "bad-unit": Claim(TASK_2, "hours", lit(2, "kg"), hours2, OBSERVED),
        "hours-as-text": Claim(TASK_2, "hours", lit("six", "h"), hours2, OBSERVED),
        "bad-status": Claim(
            TASK_2, "hours", lit(2, "h"), hours2, {"scenario": "base", "status": "estimated"}
        ),
        "undeclared-weather": Claim(
            TASK_2, "hours", lit(2, "h"), hours2, {**OBSERVED, "weather": "rain"}
        ),
        "missing-scenario": Claim(TASK_2, "hours", lit(2, "h"), hours2, {"status": "observed"}),
        "assigned-to-task": Claim(TASK_1, "assigned", obj(TASK_2), hours1, PLANNED),
        "hours-of-resource": Claim(TRUCK, "hours", lit(2, "h"), hours2, OBSERVED),
        "unknown-property": Claim(TASK_2, "cost", lit(10), hours2, OBSERVED),
        "unknown-task": Claim(TASK_9, "hours", lit(2, "h"), hours2, OBSERVED),
    }
    statements = {name: bind(profile, PRODUCER, claim) for name, claim in claims.items()}
    key = {name: row.statement_id for name, row in statements.items()}
    accepted = [
        "planned-hours-1",
        "observed-hours",
        "observed-minutes",
        "excavator-week",
        "truck-after",
        "planned-hours-r1",
        "planned-hours-r2",
    ]
    decisions = [
        decide(
            key[name],
            "accepted",
            f"2026-04-0{index + 1}T08:00:00Z",
            "matches the plan record",
            reviewer="reviewer:planner",
        )
        for index, name in enumerate(accepted)
    ]
    decisions.append(
        decide(
            key["planned-hours-r1"],
            "superseded",
            "2026-04-09T08:00:00Z",
            "plan revision r2 replaces r1",
            reviewer="reviewer:planner",
            superseded_by=key["planned-hours-r2"],
        )
    )
    foreign_claim = bind(foreign, PRODUCER, claims["planned-hours-1"])
    return PlantedInputs(
        profile=profile,
        objects=objects,
        statements={
            **statements,
            "other-profile": foreign_claim,
            "no-evidence": _without_evidence(statements["observed-hours"].model_dump(mode="json")),
        },
        decisions=chained(decisions),
        expected={
            **{name: "accepted" for name in accepted},
            "planned-hours-r1": "superseded",
            "model-estimate": "proposed",
            "storm-scenario": "proposed",
            "crew-overlap": "proposed",
            "other-profile": "profile-mismatch",
            "no-evidence": "malformed",
            **_REFUSALS,
        },
        conflicts=[
            ("observed-hours", "model-estimate"),
            ("observed-minutes", "model-estimate"),
            ("excavator-week", "crew-overlap"),
            ("truck-after", "crew-overlap"),
        ],
    )


def _without_evidence(payload: dict[str, object]) -> dict[str, object]:
    return {**payload, "evidence": []}
