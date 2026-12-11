"""Acceptance and artifact regression tests for the offline Nadra pilot."""

import json
from pathlib import Path

import pytest

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.coverage import CoverageReport, CoverageReview
from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.contracts.knowledge_map import KnowledgeMap
from kn_ontology.devtools.nadra.curation import COLLAR, OUTLET
from kn_ontology.devtools.nadra.fixture import ORCHARD, TERRACE, TRIAL
from kn_ontology.devtools.nadra.run import run


@pytest.fixture(scope="module")
def pilot_output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("nadra")
    assert run(out)["passed"]
    return out


def test_nadra_run_replays_exact_citations(pilot_output: Path) -> None:
    report = json.loads((pilot_output / "report.json").read_bytes())
    path = report["cross_source_path"]
    cross = KnowledgeMap.model_validate_json(
        (pilot_output / "initial/cross-source.json").read_bytes()
    )
    topic = KnowledgeMap.model_validate_json((pilot_output / "initial/topic.json").read_bytes())
    assert set(path["cross_source_edges"]) <= {row.edge_id for row in cross.edges}
    assert path["topic_edge"] in {row.edge_id for row in topic.edges}
    cites = {row.reference_id: row for row in (*cross.evidence, *topic.evidence)}
    assert {cites[key].reference.source_id for key in path["reference_ids"]} == {ORCHARD, TERRACE}
    for key in path["reference_ids"]:
        cited = cites[key]
        selector = cited.reference.selector
        assert isinstance(selector, TextSelector)
        assert [type(row) for row in selector.locators] == [PageLocator, NoteLocator]
        assert cited.citation and "(2026)" in cited.citation


def test_nadra_run_preserves_gap_history_and_audience(pilot_output: Path) -> None:
    report = json.loads((pilot_output / "report.json").read_bytes())
    initial = CoverageReport.model_validate_json(
        (pilot_output / "initial/coverage.json").read_bytes()
    )
    review = CoverageReview.model_validate_json((pilot_output / "gap-review.json").read_bytes())
    assert review.basis == initial.basis
    assert review.finding.status == "missing"
    assert len(report["changes"]) == 1
    assert report["changes"][0]["before_id"] == review.finding_id
    assert report["changes"][0]["after"] == "covered"

    unreadable = CoverageReport.model_validate_json(
        (pilot_output / "unreadable-page/coverage.json").read_bytes()
    )
    assert unreadable.basis.completeness == "partial"
    assert any(row.status == "unknown-input" for row in unreadable.findings)
    narrow = pilot_output / "withheld-book"
    for path in narrow.iterdir():
        output = path.read_text(encoding="ascii")
        assert all(key not in output for key in (TERRACE, COLLAR, OUTLET))
        assert "Hillside Terrace Handbook" not in output
        assert "stone-lined outlet" not in output


def test_nadra_comparison_uses_one_budget_and_reuses_the_catalog(pilot_output: Path) -> None:
    protocol = json.loads((pilot_output / "protocol.json").read_bytes())
    result = json.loads((pilot_output / "comparison.json").read_bytes())
    for name in ("lexical", "maps"):
        answers, triage = result["answers"][name], result["triage"][name]
        assert len(answers["questions"]) == len(protocol["questions"])
        assert all(
            len(row["ranked_evidence"]) <= protocol["answer_passages_per_question"]
            for row in answers["questions"]
        )
        assert triage["expectation_inspections"] == len(protocol["triage"])
        assert len(triage["followed_flags"]) <= protocol["triage_follow_ups"]
        assert all(
            len(rows) <= protocol["triage_passages_per_expectation"]
            for rows in triage["inspected_references"].values()
        )
    assert (
        result["answers"]["maps"]["complete_answers"]
        > result["answers"]["lexical"]["complete_answers"]
    )
    assert result["triage"]["maps"]["precision"] == result["triage"]["maps"]["recall"] == 1

    costs = json.loads((pilot_output / "index-costs.json").read_bytes())
    assert costs["scope_sources"] == 4
    assert costs["scope_passages"] == 12
    assert len(costs["full"]["artifact_reads"]) == 4
    assert costs["one_source_update"]["artifact_reads"] == [[TRIAL, "bucket-test.txt"]]
    for mode in ("full", "one_source_update"):
        assert len(costs[mode]["elapsed_samples_ns"]) == costs["timed_rounds_per_mode"]
        assert costs[mode]["peak_traced_bytes"] > 0


def test_nadra_refuses_to_overwrite_a_previous_run(tmp_path: Path) -> None:
    existing = tmp_path / "report.json"
    existing.write_bytes(b"original evidence")
    with pytest.raises(ValueError, match="not empty"):
        run(tmp_path)
    assert existing.read_bytes() == b"original evidence"
