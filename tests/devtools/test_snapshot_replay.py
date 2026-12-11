import sys
from pathlib import Path

import pytest

from kn_ontology.devtools import snapshot_replay


def test_the_planted_sequence_replays_and_records_each_change_kind(tmp_path: Path) -> None:
    result = snapshot_replay.report(tmp_path)
    assert result["replay_identical"] and result["first_revision_body_readable"]
    steps = result["steps"]
    assert isinstance(steps, list) and result["history_length"] == len(steps)
    kinds = {kind for step in steps for kind in step["changes"].values()}
    assert kinds == {"added", "revised", "metadata", "unrefreshed", "retired", "withdrawn"}


def test_main_refuses_a_folder_that_already_holds_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "left-over").write_text("x", encoding="ascii")
    monkeypatch.setattr(sys, "argv", ["snapshot_replay", "--out", str(tmp_path)])
    assert snapshot_replay.main() == 1
    fresh = tmp_path / "run"
    monkeypatch.setattr(sys, "argv", ["snapshot_replay", "--out", str(fresh)])
    assert snapshot_replay.main() == 0
    assert (fresh / snapshot_replay.REPORT_NAME).is_file()
