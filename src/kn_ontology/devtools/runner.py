"""The command line every replayable devtools run shares: a new output folder and one report.

A run refuses a folder that already holds output, writes ``report.json`` last, and exits 0 only
when its report passed. Input errors log one line and exit 1.
"""

import argparse
import logging
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NoReturn

from kn_ontology.contracts.catalog import json_bytes

LOGGER = logging.getLogger(__name__)
REPORT_NAME = "report.json"

Report = Mapping[str, object]
Run = Callable[[argparse.Namespace], Report]
Options = Callable[[argparse.ArgumentParser], None]


def require_empty(out: Path) -> None:
    """Refuse a folder that already holds output, so two runs never mix."""
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")


def write_report(out: Path, report: Report) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / REPORT_NAME).write_bytes(json_bytes(report))


def passed(report: Report) -> bool:
    return report.get("passed") is True


def main(
    description: str | None,
    run: Run,
    options: Options | None = None,
    succeeded: Callable[[Report], bool] = passed,
) -> int:
    """Parse ``--out`` and any run options, run, and turn the report into an exit status."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    if options is not None:
        options(parser)
    args = parser.parse_args()
    try:
        report = run(args)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / REPORT_NAME)
    return 0 if succeeded(report) else 1


def entrypoint(command: Callable[[], int]) -> NoReturn:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(command())
