import argparse
import json
import sys
from pathlib import Path

import pytest

from kn_ontology.devtools import runner


def _argv(monkeypatch: pytest.MonkeyPatch, out: Path, *extra: str) -> None:
    monkeypatch.setattr(sys, "argv", ["run", "--out", str(out), *extra])


def test_a_run_exits_by_its_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def run(args: argparse.Namespace) -> runner.Report:
        report = {"passed": args.out.name == "good"}
        runner.write_report(args.out, report)
        return report

    _argv(monkeypatch, tmp_path / "good")
    assert runner.main(None, run) == 0
    assert json.loads((tmp_path / "good" / runner.REPORT_NAME).read_bytes()) == {"passed": True}
    _argv(monkeypatch, tmp_path / "bad")
    assert runner.main(None, run) == 1
    assert runner.main(None, run, succeeded=lambda report: "passed" in report) == 0


def test_input_errors_exit_one_and_options_reach_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "left-over").write_text("x", encoding="ascii")

    def refuse(args: argparse.Namespace) -> runner.Report:
        runner.require_empty(args.out)
        return {"passed": True}

    _argv(monkeypatch, tmp_path)
    assert runner.main(None, refuse) == 1

    def options(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--archive", type=Path, required=True)

    def missing(args: argparse.Namespace) -> runner.Report:
        (args.archive / "archive.json").read_bytes()
        return {"passed": True}

    _argv(monkeypatch, tmp_path / "run", "--archive", str(tmp_path / "absent"))
    assert runner.main(None, missing, options) == 1
