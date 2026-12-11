import json
import sys
from pathlib import Path

import pytest

from kn_ontology.devtools import profile_statements


def test_the_planted_run_meets_every_check_for_both_profiles(tmp_path: Path) -> None:
    result = profile_statements.report(tmp_path)
    assert result["passed"]
    profiles = result["profiles"]
    assert isinstance(profiles, list)
    assert [row["namespace"] for row in profiles] == ["session-notes", "field-ops"]
    for row in profiles:
        assert row["unresolved_references"] == [] and row["replay_identical"]
    log = json.loads(
        (tmp_path / "session-notes" / "review" / "statement-decisions.json").read_bytes()
    )
    assert len(log) == profiles[0]["decisions"]


def test_main_refuses_a_folder_that_already_holds_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "left-over").write_text("x", encoding="ascii")
    monkeypatch.setattr(sys, "argv", ["profile_statements", "--out", str(tmp_path)])
    assert profile_statements.main() == 1
    fresh = tmp_path / "run"
    monkeypatch.setattr(sys, "argv", ["profile_statements", "--out", str(fresh)])
    assert profile_statements.main() == 0
    assert (fresh / profile_statements.REPORT_NAME).is_file()
