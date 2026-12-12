import hashlib
import json
from dataclasses import replace
from itertools import count
from pathlib import Path

import pytest

from kn_ontology.devtools.retrieval_eval.fixture import build_fixture
from kn_ontology.devtools.retrieval_eval.metrics import Comparison, decision, score
from kn_ontology.devtools.retrieval_eval.run import run
from kn_ontology.maps.retrieval import ReviewedExpansion, ReviewedPassageHit


def test_frozen_retrieval_evaluation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kn_ontology.devtools.retrieval_eval.run.perf_counter_ns", count().__next__)
    original, replay = tmp_path / "original", tmp_path / "replay"
    report = run(original)
    assert report == run(replay, reverse=True)
    assert report["decision"] == "adopt-opt-in"

    config = json.loads((original / "config.json").read_bytes())
    assert config["k"] == 10
    for name, digest in config["sha256"].items():
        data = (original / name).read_bytes()
        assert data == (replay / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest

    pairs = (original / "paired-results.json").read_bytes()
    assert pairs.isascii() and pairs == (replay / "paired-results.json").read_bytes()
    heldout = {row["question"]["name"]: row for row in json.loads(pairs)["heldout"]}
    assert len(heldout["observatory"]["added_required_ids"]) == 2
    assert len(heldout["winch"]["added_required_ids"]) == 2
    assert len(heldout["ferry"]["lost_required_ids"]) == 1
    for row in heldout.values():
        lexical, graph = row["lexical"]["citations"], row["graph"]["citations"]
        assert len(lexical) == len(graph) == 10
        assert lexical[:6] == graph[:6]
        assert not row["new_invalid_citation_ids"]
        assert all(cite["citation_problem"] is None for cite in graph)
        assert len({cite["reference_id"] for cite in graph}) == len(graph)
    assert all(
        "z-private" not in cite["reference"]["source_id"]
        for cite in heldout["terrarium"]["graph"]["citations"]
    )
    with pytest.raises(ValueError, match="not empty"):
        run(original)


def test_proposed_relationship_never_expands(tmp_path: Path) -> None:
    fixture = build_fixture(tmp_path)
    assert any(
        row.claim and row.claim.reviewed.state == "proposed"
        for row in fixture.projection.review.edges
    )
    question = next(row for row in fixture.questions if row.name == "observatory")
    hits = ReviewedExpansion(fixture.projection).search(question.query)
    assert "proposal" not in {hit.passage.key for hit in hits}
    assert any(hit.passage.key == "rule" and hit.origin is not None for hit in hits)


def test_invalid_text_does_not_count_as_evidence(tmp_path: Path) -> None:
    fixture = build_fixture(tmp_path)
    question = next(row for row in fixture.questions if row.hops == 1)
    hit = fixture.projection.index.search(question.query).hits[0]
    wrong = hit.passage.model_copy(update={"text": "Different text"})
    good = score(question, (ReviewedPassageHit(hit.passage),), fixture.resolver, (1,))
    bad = score(question, (ReviewedPassageHit(wrong),), fixture.resolver, (6_000_000,))
    assert good.all_required and not bad.all_required
    assert bad.citations[0]["citation_problem"] == "text-mismatch"
    assert not any(decision([Comparison(question, good, bad)]).values())
    assert not decision([Comparison(question, good, replace(good, elapsed_ns=(4_000_000,)))])[
        "p95_overhead_within_ceiling"
    ]
