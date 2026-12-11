import json
from html import unescape
from pathlib import Path

import pytest

from kn_ontology.contracts.knowledge_map import KnowledgeMap
from kn_ontology.devtools.ramble_session import run
from kn_ontology.testing.ramble_transcripts import ANA, BEN, FIRST, LATER, RENAMED_TITLE


def test_ramble_exports_replay_with_reversed_inputs(tmp_path: Path) -> None:
    first, replay = tmp_path / "first", tmp_path / "replay"
    report = run(first)
    assert report["passed"] is True
    assert report == run(replay, reverse=True)
    outputs = [*first.glob("*.json"), *first.glob("*/*.json"), *first.glob("*/*.md")]
    for path in outputs:
        if path.parent.name == "scheme":
            continue
        assert path.read_bytes().isascii()
        assert path.read_bytes() == (replay / path.relative_to(first)).read_bytes()
    with pytest.raises(ValueError, match="not empty"):
        run(first)


def test_ramble_answers_link_to_the_speaker_turns(tmp_path: Path) -> None:
    run(tmp_path)
    answers = json.loads((tmp_path / "answers.json").read_bytes())
    turns = json.loads((tmp_path / "turns.json").read_bytes())
    assert len(turns) == 8
    for view in ("topic", "project-alpha"):
        rows = answers[view]
        first, later = rows["first-choice"], rows["replacement"]
        assert first["value"] == "Pulse probe"
        assert later["value"] == "Thermal probe"
        assert first["review_state"] == "superseded"
        assert first["superseded_by"] == later["statement_id"]
        assert first["evidence"][0]["session_id"] == FIRST
        assert later["evidence"][0]["session_id"] == LATER
        assert later["evidence"][0]["speaker_id"] == ANA
        assert rows["dissent"]["evidence"][0]["speaker_id"] == BEN
        assert [cite["session_id"] for cite in rows["idea"]["evidence"]] == [FIRST, LATER]
        assert rows["question"]["value"] == "open"
        assert all(
            turns[cite["reference_id"]] == cite for row in rows.values() for cite in row["evidence"]
        )
    assert answers["time-first"]["first-choice"]["review_state"] == "accepted"
    assert "replacement" not in answers["time-first"]
    assert answers["status-open"]["question"]["evidence"][0]["start_ms"] is None


def test_markdown_shows_times_and_renamed_citation(tmp_path: Path) -> None:
    run(tmp_path)
    text = unescape((tmp_path / "project-alpha" / "review.md").read_text(encoding="ascii"))
    assert "Event time [2026-03-01, 2026-03-02)" in text
    assert "Effective time [2026-03-10, unbounded)" in text
    assert "[Replacement statement]" in text
    renamed = KnowledgeMap.model_validate_json((tmp_path / "renamed" / "topic.json").read_bytes())
    citations = {row.citation for row in renamed.evidence if row.reference.source_id == LATER}
    assert citations == {f"{RENAMED_TITLE} (2026-03-10), Ana, Ben"}
