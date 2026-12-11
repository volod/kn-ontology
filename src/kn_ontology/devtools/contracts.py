"""Generate or check the versioned schema exports for the repository."""

import argparse
import logging
from pathlib import Path

from kn_ontology.contracts.catalog import published_families, schema_exports
from kn_ontology.devtools.project_root import discover_project_root

LOGGER = logging.getLogger(__name__)


def check(schema_root: Path) -> list[str]:
    expected = schema_exports(published_families())
    actual = {
        path.relative_to(schema_root).as_posix(): path.read_bytes()
        for path in schema_root.glob("*/*.schema.json")
    }
    differences = sorted(expected.keys() ^ actual.keys())
    differences.extend(
        sorted(path for path in expected.keys() & actual.keys() if expected[path] != actual[path])
    )
    return sorted(differences)


def generate(schema_root: Path) -> None:
    for relative, payload in schema_exports(published_families()).items():
        path = schema_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "generate"))
    action = parser.parse_args().action
    schema_root = discover_project_root() / "schemas"
    if action == "generate":
        generate(schema_root)
        return 0
    differences = check(schema_root)
    for path in differences:
        LOGGER.error("Schema export differs from the catalog: %s", path)
    return int(bool(differences))


if __name__ == "__main__":
    raise SystemExit(main())
