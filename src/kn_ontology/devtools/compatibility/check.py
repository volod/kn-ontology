"""Check the installed library against the committed release baseline.

``check`` captures the installed library, compares it to the baseline, and compares the committed
schema files to the released digests. ``--report DIR`` keeps the capture and the findings.
"""

import argparse
import json
import logging
from pathlib import Path

from kn_ontology.devtools.compatibility.compare import compare, schema_file_findings
from kn_ontology.devtools.compatibility.outputs import canonical_bytes
from kn_ontology.devtools.compatibility.probe import capture
from kn_ontology.devtools.project_root import discover_project_root

LOGGER = logging.getLogger(__name__)
RELEASE_REF = "v1.0.0"
BASELINE_RELATIVE = Path(f"tests/compatibility/release-{RELEASE_REF}.json")
SCHEMAS_DIRNAME = "schemas"
CAPTURE_NAME = "capture.json"
FINDINGS_NAME = "findings.json"


def load_capture(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_bytes())
    return loaded


def check(baseline: dict[str, object], schema_root: Path | None) -> tuple[object, list[str]]:
    """The current capture and every way it breaks the baseline."""
    current = capture()
    findings = compare(baseline, current)
    if schema_root is not None:
        findings.extend(schema_file_findings(baseline, schema_root))
    return current, findings


def write_report(folder: Path, current: object, findings: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / CAPTURE_NAME).write_bytes(canonical_bytes(current))
    (folder / FINDINGS_NAME).write_bytes(canonical_bytes(findings))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="project root holding the baseline and schemas")
    parser.add_argument("--baseline", type=Path, help="release capture to compare against")
    parser.add_argument("--report", type=Path, help="folder for the capture and the findings")
    parser.add_argument(
        "--no-schema-files", action="store_true", help="skip the committed schema files"
    )
    args = parser.parse_args()
    root = args.root or discover_project_root()
    baseline_path = args.baseline or root / BASELINE_RELATIVE
    baseline = load_capture(baseline_path)
    schema_root = None if args.no_schema_files else root / SCHEMAS_DIRNAME
    current, findings = check(baseline, schema_root)
    if args.report is not None:
        write_report(args.report, current, findings)
    for finding in findings:
        LOGGER.error("Release compatibility: %s", finding)
    if not findings:
        LOGGER.info("Matches the %s release baseline.", baseline_path.name)
    return int(bool(findings))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
