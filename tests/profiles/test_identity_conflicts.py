"""Accepted identities group references; conflicts need exclusive values in overlapping scopes."""

from kn_ontology.contracts.anchors import EvidenceReference
from kn_ontology.contracts.statements import (
    ProducerObject,
    Statement,
    StatementBody,
    TimeInterval,
    make_statement,
)
from kn_ontology.devtools.profile_statements import build
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.profiles.values import overlaps
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.observation_statements import OBSERVED, PRODUCER, TASK_1, TASK_2
from kn_ontology.testing.profiles import PROBE_CONCEPT, SCHEME_ID, SENSOR_CONCEPT
from kn_ontology.testing.session_statements import PULSE_S1, PULSE_S2, THERMAL, THERMAL_IDEA
from kn_ontology.testing.statements import Claim, PlantedInputs, bind, lit, obj, producer_object


def test_an_accepted_mapping_identity_keeps_each_member_and_its_evidence(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    record = build(session, schemes).record
    accepted = [row for row in record.identities if row.state == "accepted"]
    assert [row.identity.members for row in accepted] == [[PULSE_S1, PULSE_S2]]
    assert accepted[0].identity.reference is not None
    assert accepted[0].decisions == []
    objects = {row.object_id: row for row in record.objects}
    planted = {row.object_id: row for row in session.objects if not isinstance(row, dict)}
    for member in (PULSE_S1, PULSE_S2):
        assert objects[member] == planted[member]
        assert objects[member].evidence
    assert objects[PULSE_S1].evidence != objects[PULSE_S2].evidence


def test_homonyms_stay_apart_and_their_values_never_conflict(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    result = build(session, schemes)
    grouped = {
        key
        for row in result.record.identities
        if row.state == "accepted"
        for key in row.identity.members
    }
    assert THERMAL not in grouped and THERMAL_IDEA not in grouped
    leads = {(row.code, row.target_id) for row in result.diagnostics if row.status == "lead"}
    assert ("shared-label", THERMAL) in leads
    assert ("unsafe-identity", THERMAL) in leads
    subjects = {row.subject for row in result.record.conflicts}
    assert THERMAL_IDEA not in subjects


def test_a_value_through_an_accepted_identity_is_the_same_value(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    record = build(session, schemes).record
    pairs = [set(row.statements) for row in record.conflicts]
    same = {session.key("beta-choice"), session.key("beta-same-identity")}
    assert same not in pairs
    assert {session.key("final-choice"), session.key("model-choice")} in pairs


def test_units_scopes_and_effective_time_decide_conflicts(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    record = build(observations, schemes).record
    pairs = [set(row.statements) for row in record.conflicts]
    key = observations.key
    assert {key("observed-hours"), key("observed-minutes")} not in pairs
    for disjoint in ("storm-scenario", "planned-hours-r2"):
        assert {key("model-estimate"), key(disjoint)} not in pairs
    assert {key("excavator-week"), key("truck-after")} not in pairs
    assert {key("excavator-week"), key("crew-overlap")} in pairs
    assert all(row.subject in {TASK_1, TASK_2} for row in record.conflicts)


def test_event_and_recording_times_do_not_scope_a_conflict(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    evidence = _evidence(observations)
    base = bind(
        observations.profile, PRODUCER, Claim(TASK_2, "completed", lit(True), evidence, OBSERVED)
    )
    other = bind(
        observations.profile, PRODUCER, Claim(TASK_2, "completed", lit(False), evidence, OBSERVED)
    )
    timed = _retimed(other)
    result = build_statement_set(
        observations.profile, observations.objects, [base, timed], schemes=schemes
    )
    assert len(result.record.conflicts) == 1
    assert result.record.conflicts[0].statements == sorted([base.statement_id, timed.statement_id])


def test_half_open_intervals_touching_at_one_instant_do_not_overlap() -> None:
    week = TimeInterval(start="2026-04-01", end="2026-04-08")
    after = TimeInterval(start="2026-04-08T00:00:00+00:00")
    shifted = TimeInterval(start="2026-04-08T01:00:00+02:00")
    assert not overlaps(week, after)
    assert overlaps(week, shifted)
    assert overlaps(None, week)
    assert overlaps(TimeInterval(end="2026-04-02"), week)


def _evidence(planted: PlantedInputs) -> list[EvidenceReference]:
    found = planted.statements["observed-hours"]
    assert isinstance(found, Statement)
    return list(found.evidence)


def _retimed(row: Statement) -> Statement:
    payload = row.model_dump(mode="json", exclude={"statement_id"})
    payload["event_time"] = {"start": "2020-01-01", "end": "2020-01-02"}
    payload["recorded_at"] = "2030-01-01T00:00:00Z"
    return make_statement(StatementBody.model_validate(payload))


def test_mapping_identities_that_share_a_member_accept_only_the_first(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    def component(key: str, *refs: str) -> ProducerObject:
        rows = [(SCHEME_ID, ref, "exactMatch", "accepted") for ref in refs]
        return producer_object(key, "component", key, [], rows)  # type: ignore[arg-type]

    objects = [
        component("ramble:c/both", PROBE_CONCEPT, SENSOR_CONCEPT),
        component("ramble:c/probe", PROBE_CONCEPT),
        component("ramble:c/sensor", SENSOR_CONCEPT),
    ]
    result = build_statement_set(session.profile, objects, [], schemes=schemes)
    states = sorted(row.state for row in result.record.identities)
    assert states == ["accepted", "proposed"]
    assert [row.code for row in result.diagnostics] == ["overlapping-identity"]


def test_an_object_property_refuses_a_literal_and_a_literal_property_an_object(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    evidence = _evidence(observations)
    literal = Claim(TASK_1, "assigned", lit("truck"), evidence, OBSERVED)
    pointer = Claim(TASK_1, "hours", obj(TASK_2), evidence, OBSERVED)
    statements = [bind(observations.profile, PRODUCER, claim) for claim in (literal, pointer)]
    result = build_statement_set(
        observations.profile, observations.objects, statements, schemes=schemes
    )
    assert result.record.statements == []
    details = sorted(row.detail for row in result.diagnostics if row.code == "datatype")
    assert details == ["assigned takes an object, not a literal", "hours takes a quantity literal"]
