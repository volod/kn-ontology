"""Evaluate planted coverage across two snapshots and incomplete-input controls."""

import argparse
import logging
from dataclasses import asdict
from pathlib import Path

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import EvidenceAnchor, TextEvidence, reference_id
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.coverage import CoverageReport, CoverageReview, Status
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.coverage.evaluate import evaluate_coverage
from kn_ontology.coverage.review import adjudicate, compare_coverage, review_queue
from kn_ontology.devtools.coverage_cases import (
    INITIAL,
    LATER,
    SCOPE,
    UNREADABLE,
    UNREADABLE_LABELS,
    VERIFIED,
    prepare_cases,
    profile,
    record,
)
from kn_ontology.testing.knowledge_maps import SECRET_CITATION, MapFixture, planted_maps
from kn_ontology.testing.passages import WITHHELD, WITHHELD_TOKEN

LOGGER = logging.getLogger(__name__)
_LABELS = {
    "initial": INITIAL,
    "later": LATER,
    "unreadable": UNREADABLE_LABELS,
    "partial": UNREADABLE_LABELS,
}
_ACTIONABLE = {"missing", "weak", "conflicting", "unresolved-identity", "unknown-input"}


def _metrics(report: CoverageReport, labels: dict[str, Status]) -> dict[str, object]:
    queue = {row.expectation.expectation_id for row in review_queue(report)}
    expected = {key for key, status in labels.items() if status in _ACTIONABLE}
    matches = len(expected & queue)
    return {
        "precision": matches / len(queue),
        "recall": matches / len(expected),
        "queue_items": len(queue),
        "all_expectations": len(labels),
    }


def _exact_citations(fixture: MapFixture, catalog: PassageCatalog, report: CoverageReport) -> bool:
    passages = {
        reference_id(row.reference): row.text
        for part in catalog.partitions
        for row in part.passages
    }
    resolver = EvidenceResolver(
        fixture.publisher.history(),
        fixture.publisher,
        {"text": TextResolver()},
        lambda ref: reference_id(ref) in passages,
    )
    for finding in report.findings:
        for cite in finding.evidence:
            outcome = resolver.resolve(cite.reference, allow_historical=True)
            if not isinstance(outcome, EvidenceAnchor) or not isinstance(
                outcome.evidence, TextEvidence
            ):
                return False
            if outcome.evidence.text != passages[cite.reference_id]:
                return False
    return True


def _labels_match(current: CoverageReport, expected: dict[str, Status]) -> bool:
    return {row.expectation.expectation_id: row.status for row in current.findings} == expected


def _scoped(reports: dict[str, CoverageReport]) -> bool:
    return all(
        report.basis.scope == SCOPE
        and all(row.reason and row.expectation.rationale for row in report.findings)
        for report in reports.values()
    )


def _public(reports: dict[str, CoverageReport]) -> bool:
    forbidden = (WITHHELD, WITHHELD_TOKEN, SECRET_CITATION, UNREADABLE)
    return all(
        all(token not in row.model_dump_json() for token in forbidden) for row in reports.values()
    )


def _checks(
    fixture: MapFixture,
    reports: dict[str, CoverageReport],
    catalogs: dict[str, PassageCatalog],
    review: CoverageReview,
) -> dict[str, bool]:
    initial, later = reports["initial"], reports["later"]
    coverage = profile(fixture)
    clean = evaluate_coverage(
        fixture.snapshot,
        fixture.catalog,
        fixture.profile,
        record(fixture, fixture.catalog, include_hidden=False),
        coverage,
        SCOPE,
    )
    changes = compare_coverage(initial, later)
    new_calibration = next(
        row for row in later.findings if row.expectation.expectation_id == "calibration"
    )
    return {
        "curator_labels_match": all(
            _labels_match(row, _LABELS[key]) for key, row in reports.items()
        ),
        "scope_and_rationale": _scoped(reports),
        "complete_gap_closes": len(changes) == 1
        and changes[0].expectation_id == "calibration"
        and [row.reference.source_id for row in new_calibration.evidence] == [VERIFIED],
        "complete_and_partial_distinct": reports["partial"].basis.declared_completeness == "partial"
        and reports["unreadable"].basis.declared_completeness == "complete"
        and reports["unreadable"].basis.completeness == "partial"
        and [row.code for row in catalogs["unreadable"].diagnostics] == ["undecodable"],
        "exact_citations": all(
            _exact_citations(fixture, catalogs[key], row) for key, row in reports.items()
        ),
        "withheld_inputs_absent": initial == clean and _public(reports),
        "verdict_retains_old_basis": review.basis == initial.basis
        and review.finding.status == "missing"
        and CoverageReview.model_validate_json(review.model_dump_json()) == review,
    }


def run(out: Path, *, reverse: bool = False) -> dict[str, object]:
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    fixture = planted_maps(out / "store", reverse=reverse)
    snapshots, catalogs = prepare_cases(fixture)
    coverage = profile(fixture)
    reports = {
        key: evaluate_coverage(
            snapshots[key], catalog, fixture.profile, record(fixture, catalog), coverage, SCOPE
        )
        for key, catalog in catalogs.items()
    }
    review = adjudicate(
        reports["initial"],
        "calibration",
        disposition="verified",
        reviewer="curator:planted",
        reason="No verification statement was available in the complete scope.",
        decided_at="2026-04-03",
    )
    checks = _checks(fixture, reports, catalogs, review)
    for key, row in reports.items():
        (out / f"{key}.json").write_bytes(json_bytes(row.model_dump(mode="json")))
    (out / "profile.json").write_bytes(json_bytes(coverage.model_dump(mode="json")))
    (out / "review.json").write_bytes(json_bytes(review.model_dump(mode="json")))
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "triage": {key: _metrics(row, _LABELS[key]) for key, row in reports.items()},
        "changes": [asdict(row) for row in compare_coverage(reports["initial"], reports["later"])],
    }
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    args = parser.parse_args()
    try:
        report = run(args.out)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
