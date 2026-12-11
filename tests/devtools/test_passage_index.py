import json
import sys
from pathlib import Path

import pytest

from kn_ontology.devtools import passage_index


def test_planted_run_verifies_all_acceptance_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["passage_index", "--out", str(tmp_path)])
    assert passage_index.main() == 0
    result = json.loads((tmp_path / "report.json").read_bytes())
    assert result["passed"] and all(result["checks"].values())
    assert passage_index.main() == 1
