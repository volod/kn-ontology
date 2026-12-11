from pathlib import Path

from kn_ontology.devtools.knowledge_maps import run


def test_planted_map_run(tmp_path: Path) -> None:
    result = run(tmp_path)
    assert result["passed"] is True
    assert (tmp_path / "default" / "review.md").is_file()
    assert (tmp_path / "faceted" / "queries.json").is_file()
    assert (tmp_path / "relation-proposed" / "topic.json").is_file()
