"""Run the arxiv-int interchange trial on a pinned archive and report what crossed intact."""

import argparse
import hashlib
import logging
from pathlib import Path

from pydantic import JsonValue

from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.devtools.arxiv_int.claims import CLAIMS, PROFILE, anchored_statements
from kn_ontology.devtools.arxiv_int.compare import Context, canonical, citations, spans
from kn_ontology.devtools.arxiv_int.gaps import selector_gaps
from kn_ontology.devtools.arxiv_int.identity import identity_findings
from kn_ontology.devtools.arxiv_int.lineage import controls, renditions
from kn_ontology.devtools.arxiv_int.native import (
    PRODUCER_COMMIT,
    Archive,
    Rendition,
    read_archive,
)
from kn_ontology.devtools.arxiv_int.project import catalog, publish, resolver
from kn_ontology.passages.build import catalog_bytes
from kn_ontology.profiles.build import statement_set_bytes
from kn_ontology.snapshot.build import snapshot_bytes

LOGGER = logging.getLogger(__name__)
Row = dict[str, JsonValue]


class _Trial:
    """Output files and rows by name, and the acceptance checks met while writing them."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.checks: dict[str, bool] = {}
        self.rows: dict[str, list[JsonValue]] = {
            name: [] for name in ("citations", "leads", "spans", "statements")
        }

    def add(self, name: str, passed: bool) -> None:
        self.checks[name] = self.checks.get(name, True) and passed

    def extend(self, name: str, rendition: str, rows: list[Row]) -> None:
        self.rows[name].extend({"rendition": rendition, **row} for row in rows)


def _cite(trial: _Trial, rendition: Rendition, found: PassageCatalog, context: Context) -> None:
    result = citations(rendition, found, context)
    trial.add("citations_match_native", result.matched)
    trial.add("expected_leads", result.led)
    trial.extend("citations", rendition.pin.name, result.rows)
    trial.extend("leads", rendition.pin.name, result.leads)


def _open(trial: _Trial, rendition: Rendition, context: Context) -> None:
    revision, _, opener = context
    span_rows, spans_ok = spans(rendition, revision, opener)
    canonical_rows, canonical_ok = canonical(rendition, revision, opener)
    trial.add("spans_resolve", spans_ok)
    trial.add("canonical_resolve", canonical_ok)
    span_json: list[JsonValue] = [*span_rows]
    canonical_json: list[JsonValue] = [*canonical_rows]
    trial.extend("spans", rendition.pin.name, [{"spans": span_json, "canonical": canonical_json}])


def _state(trial: _Trial, rendition: Rendition, context: Context) -> None:
    revision, _, opener = context
    anchored = anchored_statements(rendition, revision)
    record = anchored.report.record
    evidence = opener.resolve_all(
        ref for row in record.statements for ref in row.statement.evidence
    )
    trial.add(
        "statements_anchor",
        len(record.statements) == len(CLAIMS)
        and not evidence.diagnostics
        and not anchored.report.diagnostics,
    )
    trial.files[f"statements/{rendition.pin.name}.json"] = statement_set_bytes(record)
    row: Row = {
        "statements": len(record.statements),
        "statement_ids": [item.statement.statement_id for item in record.statements],
        "unanchored": [*anchored.unanchored],
        "diagnostics": [item.model_dump(mode="json") for item in anchored.report.diagnostics],
        "evidence_diagnostics": [item.model_dump(mode="json") for item in evidence.diagnostics],
    }
    trial.extend("statements", rendition.pin.name, [row])


def _outputs(archive: Archive) -> _Trial:
    trial = _Trial()
    published = publish(archive)
    trial.add("identity_formulas", not identity_findings(archive))
    catalogs = [catalog(published, archive, index) for index in range(len(archive.renditions))]
    for index, rendition in enumerate(archive.renditions):
        context = (published.revisions[index], published.inventory, resolver(published, index))
        trial.files[f"catalogs/{rendition.pin.name}.json"] = catalog_bytes(catalogs[index])
        _cite(trial, rendition, catalogs[index], context)
        _open(trial, rendition, context)
        _state(trial, rendition, context)
    for index, snapshot in enumerate(published.snapshots):
        trial.files[f"snapshots/{index}-{snapshot.snapshot_id}.json"] = snapshot_bytes(snapshot)
    lineage, lineage_checks = renditions(archive, published, catalogs)
    for name, passed in lineage_checks.items():
        trial.add(name, passed)
    probes, probes_ok = controls(archive, published)
    trial.add("diagnostic_controls", probes_ok)
    rows = trial.rows
    trial.files["citations.json"] = json_bytes(
        {"citations": rows["citations"], "leads": rows["leads"]}
    )
    trial.files["spans.json"] = json_bytes(rows["spans"])
    trial.files["statements.json"] = json_bytes(rows["statements"])
    trial.files["profile.json"] = json_bytes(PROFILE.model_dump(mode="json"))
    trial.files["renditions.json"] = json_bytes(lineage)
    trial.files["selector-gaps.json"] = json_bytes(selector_gaps(archive.renditions))
    trial.files["diagnostic-controls.json"] = json_bytes(probes)
    return trial


def _native_digests(archive: Archive) -> set[str]:
    rows = [*archive.inventory, *(item for row in archive.renditions for item in row.artifacts)]
    digests = {hashlib.sha256(row.data).hexdigest() for row in rows}
    return digests | {row.document.content_hash for row in archive.renditions}


def run(out: Path, archive_dir: Path) -> Row:
    if out.resolve().is_relative_to(archive_dir.resolve()):
        raise ValueError("output folder must be outside the producer archive")
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    archive = read_archive(archive_dir)
    trial = _outputs(archive)
    trial.add("replay_identical", _outputs(read_archive(archive_dir)).files == trial.files)
    native = _native_digests(archive)
    trial.add(
        "archive_not_copied",
        not any(hashlib.sha256(data).hexdigest() in native for data in trial.files.values()),
    )
    checks: Row = dict(trial.checks)
    files: list[JsonValue] = [*sorted(trial.files)]
    renditions_run: list[JsonValue] = [row.pin.name for row in archive.renditions]
    report: Row = {
        "passed": all(trial.checks.values()),
        "checks": checks,
        "producer_commit": PRODUCER_COMMIT,
        "renditions": renditions_run,
        "occurrences": len(archive.occurrences),
        "files": files,
    }
    for path, data in sorted(trial.files.items()):
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, required=True, help="directory holding archive.json"
    )
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    args = parser.parse_args()
    try:
        report = run(args.out, args.archive)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
