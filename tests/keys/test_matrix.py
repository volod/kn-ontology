"""A changed normative case requires a reviewed test mapping."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]


def test_matrix():
    spec = (ROOT / "docs/design/identifiers.md").read_text(encoding="ascii")
    matrix = (ROOT / "docs/impl/current/identifier-coverage.md").read_text(encoding="ascii")
    cases = spec.split("## Corner cases")[1].split("## Example vectors")[0]
    expected = [
        line
        for line in cases.splitlines()
        if line.startswith("| ") and not line.startswith(("| Case", "| ---"))
    ]
    actual = matrix.split("## Cases")[1].strip().splitlines()[2:]
    tests = {
        node.name
        for path in Path(__file__).parent.glob("test_*.py")
        for node in ast.parse(path.read_text(encoding="ascii")).body
        if isinstance(node, ast.FunctionDef)
    }
    for index, (line, case) in enumerate(zip(actual, expected, strict=True), 1):
        _, number, owner, test, description = line.split("|", 4)
        assert int(number) == index and "|" + description == case
        assert f"| {owner.strip()} |" in matrix.split("## Cases")[0]
        if owner.strip() == "Core":
            assert test.strip(" `") in tests
