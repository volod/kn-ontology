import json
import sys
from pathlib import Path

import pytest

from kn_ontology.contracts.anchors import CODE_STATUS
from kn_ontology.devtools import anchor_resolution


def test_the_planted_run_matches_every_case_and_replays(tmp_path: Path) -> None:
    result = anchor_resolution.report(tmp_path)
    assert result["all_cases_match"] and result["ontology_spans_exact"]
    assert result["replay_identical"]
    rows = result["cases"]
    assert isinstance(rows, list)
    statuses = {CODE_STATUS[row["outcome"]] for row in rows if row["outcome"] != "evidence"}
    assert statuses == {"invalid", "stale", "unresolved", "inaccessible"}
    retained = json.loads((tmp_path / anchor_resolution.RETAINED_NAME).read_bytes())
    assert [row["current"] for row in retained["anchors"]] == [False, False]


def test_main_refuses_a_folder_that_already_holds_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "left-over").write_text("x", encoding="ascii")
    monkeypatch.setattr(sys, "argv", ["anchor_resolution", "--out", str(tmp_path)])
    assert anchor_resolution.main() == 1
    fresh = tmp_path / "run"
    monkeypatch.setattr(sys, "argv", ["anchor_resolution", "--out", str(fresh)])
    assert anchor_resolution.main() == 0
    assert (fresh / anchor_resolution.REPORT_NAME).is_file()
