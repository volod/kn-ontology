from pathlib import Path

import pytest
from jsonschema import validate

from kn_ontology.contracts.catalog import json_schema, published_families
from kn_ontology.contracts.coverage import CoverageProfile, CoverageReport, CoverageReview
from kn_ontology.contracts.statements import Qualifier
from kn_ontology.coverage.evaluate import evaluate_coverage
from kn_ontology.coverage.review import adjudicate, compare_coverage, review_queue
from kn_ontology.devtools.coverage_cases import SCOPE, profile, record
from kn_ontology.devtools.coverage_profiles import run
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.testing.knowledge_maps import PULSE_OBJECT, WARNING, planted_maps
from kn_ontology.testing.statements import Claim, bind, lit


def test_planted_run_round_trips_and_replays(tmp_path: Path) -> None:
    first, replay = tmp_path / "first", tmp_path / "replay"
    result = run(first)
    assert result["passed"] is True
    assert result == run(replay, reverse=True)
    for filename in ("profile", "initial", "later", "partial", "unreadable", "review", "report"):
        name = filename + ".json"
        assert (first / name).read_bytes() == (replay / name).read_bytes()

    initial = CoverageReport.model_validate_json((first / "initial.json").read_bytes())
    later = CoverageReport.model_validate_json((first / "later.json").read_bytes())
    review = CoverageReview.model_validate_json((first / "review.json").read_bytes())
    coverage = CoverageProfile.model_validate_json((first / "profile.json").read_bytes())
    assert [row.expectation.expectation_id for row in review_queue(initial)] == [
        "status",
        "calibration",
        "ambiguous",
        "nearby-phrase",
        "warning-status",
    ]
    assert review.finding_id == compare_coverage(initial, later)[0].before_id
    assert review.finding == review_queue(initial)[1]
    assert (
        review.finding.evidence
        and review.finding.evidence[0].reference.source_id == "planted:pulse-book"
    )
    for row in (coverage, initial, review):
        family = next(item for item in published_families() if item.schema_id == row.schema_id)
        validate(row.model_dump(mode="json"), json_schema(family))


def test_scoped_statement_can_conflict_with_unqualified_statement(tmp_path: Path) -> None:
    fixture = planted_maps(tmp_path)
    original = record(fixture, fixture.catalog, include_hidden=False)
    available = next(row.evidence for row in original.objects if row.object_id == WARNING)
    outside_scope = bind(
        fixture.profile, "planted", Claim(PULSE_OBJECT, "status", lit("retired"), available)
    )
    review = build_statement_set(
        fixture.profile,
        original.objects,
        [*(row.statement for row in original.statements), outside_scope],
        identities=[row.identity for row in original.identities],
        decisions=original.decisions,
    )
    coverage = profile(fixture)
    expectation = next(row for row in coverage.expectations if row.expectation_id == "status")
    criterion = expectation.criterion.model_copy(
        update={
            "qualifiers": (Qualifier(name="project", value="instruments"),),
            "value": lit("open"),
        }
    )
    narrowed = coverage.model_copy(
        update={"expectations": (expectation.model_copy(update={"criterion": criterion}),)}
    )
    found = evaluate_coverage(
        fixture.snapshot, fixture.catalog, fixture.profile, review.record, narrowed, SCOPE
    ).findings[0]
    assert found.status == "conflicting"
    assert outside_scope.statement_id in found.record_ids
    assert {row.reference.source_id for row in found.evidence} >= {
        "planted:pulse-book",
        "planted:field-notes",
    }


def test_review_and_comparison_refuse_mismatched_basis(tmp_path: Path) -> None:
    run(tmp_path)
    initial = CoverageReport.model_validate_json((tmp_path / "initial.json").read_bytes())
    modified = initial.model_copy(
        update={"basis": initial.basis.model_copy(update={"profile_digest": "1" * 64})}
    )
    with pytest.raises(ValueError, match="same collection, scope, and profile"):
        compare_coverage(initial, modified)
    with pytest.raises(ValueError, match="unknown coverage expectation"):
        adjudicate(
            initial,
            "unknown",
            disposition="deferred",
            reviewer="reviewer",
            reason="Wait",
            decided_at="2026-04-05",
        )
    review = CoverageReview.model_validate_json((tmp_path / "review.json").read_bytes())
    with pytest.raises(ValueError, match="finding ID differs"):
        CoverageReview.model_validate({**review.model_dump(), "basis": modified.basis})
