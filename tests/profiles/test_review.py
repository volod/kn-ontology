"""Only recorded decisions change review state, and rejected or superseded rows keep evidence."""

from pathlib import Path

import pytest

from kn_ontology.contracts.anchors import EvidenceReference
from kn_ontology.contracts.statement_set import ReviewDecision, make_identity
from kn_ontology.devtools.profile_statements import build
from kn_ontology.profiles.build import StatementReport, accepted_statements, build_statement_set
from kn_ontology.profiles.review import (
    apply_decisions,
    read_statement_decisions,
    save_statement_decision,
)
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.observation_statements import OBSERVED, PRODUCER, TASK_2
from kn_ontology.testing.review import FolderReviewStore
from kn_ontology.testing.session_statements import ANA, ANA_K, PULSE_S1
from kn_ontology.testing.statements import Claim, PlantedInputs, bind, decide, lit

LATER = "2026-05-01T00:00:00Z"


def test_rejected_and_superseded_statements_keep_evidence_and_decisions(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    record = build(session, schemes).record
    rows = {row.statement.statement_id: row for row in record.statements}
    first = rows[session.key("first-choice")]
    assert first.state == "superseded"
    assert first.superseded_by == session.key("final-choice")
    assert first.statement == session.statements["first-choice"]
    assert len(first.decisions) == 2
    dropped = rows[session.key("idea-dropped")]
    assert dropped.state == "rejected" and dropped.statement.evidence
    logged = {row.decision_id: row for row in record.decisions}
    assert [logged[key].verdict for key in first.decisions] == ["accepted", "superseded"]
    assert logged[first.decisions[1]].reviewer == "reviewer:planted"
    accepted = {row.statement_id for row in accepted_statements(record)}
    assert session.key("first-choice") not in accepted
    assert session.key("model-choice") not in accepted
    assert session.key("final-choice") in accepted


def test_the_review_store_refuses_duplicates_and_impossible_transitions(
    observations: PlantedInputs, tmp_path: Path
) -> None:
    store = FolderReviewStore(tmp_path)
    key = observations.key("model-estimate")
    accept = decide(key, "accepted", "2026-04-02T00:00:00Z", "checked")
    with store.lock():
        save_statement_decision(store, accept)
        with pytest.raises(ValueError, match="already recorded"):
            save_statement_decision(store, accept)
        with pytest.raises(ValueError, match="target is accepted and cannot become rejected"):
            save_statement_decision(store, decide(key, "rejected", LATER, "changed mind"))
        replacement = observations.key("storm-scenario")
        early = decide(key, "superseded", LATER, "replaced", superseded_by=replacement)
        with pytest.raises(ValueError, match="replacement statement is not accepted"):
            save_statement_decision(store, early)
    assert read_statement_decisions(store) == [accept]
    unchanged = (tmp_path / "statement-decisions.json").stat().st_mtime_ns
    store.write("statement-decisions.json", (tmp_path / "statement-decisions.json").read_text())
    assert (tmp_path / "statement-decisions.json").stat().st_mtime_ns == unchanged


def test_decisions_apply_in_decision_time_order_whatever_the_input_order(
    observations: PlantedInputs,
) -> None:
    forward = apply_decisions(observations.decisions)
    backward = apply_decisions(observations.decisions[::-1])
    assert forward.states == backward.states
    assert forward.applied == backward.applied
    # A supersession dated before its replacement's acceptance is refused.
    old, new = observations.key("planned-hours-r1"), observations.key("planned-hours-r2")
    early = [
        decide(old, "accepted", "2026-04-01T00:00:00Z", "ok"),
        decide(old, "superseded", "2026-04-02T00:00:00Z", "r2", superseded_by=new),
        decide(new, "accepted", "2026-04-03T00:00:00Z", "ok"),
    ]
    outcome = apply_decisions(early)
    assert outcome.state(old) == "accepted" and len(outcome.refused) == 1


def test_a_supersession_must_replace_the_same_property_of_the_same_subject(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    old = observations.key("planned-hours-1")
    other = observations.key("observed-hours")
    decisions = [
        decide(old, "accepted", "2026-04-01T00:00:00Z", "ok"),
        decide(other, "accepted", "2026-04-01T00:00:00Z", "ok"),
        decide(old, "superseded", LATER, "wrong task", superseded_by=other),
    ]
    result = _build(observations, schemes, decisions)
    states = {row.statement.statement_id: row.state for row in result.record.statements}
    assert states[old] == "accepted"
    refused = [row for row in result.diagnostics if row.code == "invalid-decision"]
    assert [row.detail for row in refused] == [
        "a replacement states the same property of the same subject"
    ]


def test_a_decision_about_an_input_that_is_not_admitted_is_an_orphan_lead(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    orphan = decide(observations.key("bad-unit"), "accepted", LATER, "accepted by mistake")
    result = _build(observations, schemes, [orphan])
    assert orphan not in result.record.decisions
    found = [row for row in result.diagnostics if row.target_id == orphan.decision_id]
    assert [(row.status, row.code) for row in found] == [("lead", "unknown-target")]


def test_an_identity_overlapping_an_accepted_one_cannot_be_accepted(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    merge = make_identity("Ana", [ANA, ANA_K])
    again = make_identity("Ana and the probe owner", [ANA, ANA_K, "ramble:person/ben"])
    decisions = [
        decide(merge.identity_id, "accepted", "2026-03-12T00:00:00Z", "same person"),
        decide(again.identity_id, "accepted", "2026-03-13T00:00:00Z", "bigger group"),
    ]
    result = build_statement_set(
        session.profile,
        session.objects,
        [],
        identities=[merge, again],
        decisions=decisions,
        schemes=schemes,
    )
    states = {row.identity.identity_id: row.state for row in result.record.identities}
    assert states[merge.identity_id] == "accepted"
    assert states[again.identity_id] == "proposed"
    codes = {row.code for row in result.diagnostics}
    assert "invalid-decision" in codes
    # The accepted merge resolves the shared-label lead for Ana; mapping identities stay.
    assert ("shared-label", ANA) not in {(row.code, row.target_id) for row in result.diagnostics}
    assert any(PULSE_S1 in row.identity.members for row in result.record.identities)


def test_only_review_proposals_are_accepted_as_identity_inputs(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    mapped = build(session, schemes).record.identities
    derived = next(row.identity for row in mapped if row.identity.basis == "mapping")
    result = build_statement_set(
        session.profile, session.objects, [], identities=[derived, {"label": "x"}], schemes=schemes
    )
    codes = sorted(row.code for row in result.diagnostics if row.status == "refused")
    assert codes.count("malformed") == 3  # the two payloads and the planted malformed object


def _build(
    planted: PlantedInputs, schemes: list[Scheme], decisions: list[ReviewDecision]
) -> StatementReport:
    claim = Claim(TASK_2, "completed", lit(True), _evidence(planted), OBSERVED)
    extra = bind(planted.profile, PRODUCER, claim)
    return build_statement_set(
        planted.profile,
        planted.objects,
        [*planted.statements.values(), extra],
        decisions=decisions,
        schemes=schemes,
    )


def _evidence(planted: PlantedInputs) -> list[EvidenceReference]:
    found = planted.statements["observed-hours"]
    assert not isinstance(found, dict)
    return list(found.evidence)
