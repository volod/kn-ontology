"""Compare like-for-like findings and retain the basis of human review decisions."""

from dataclasses import dataclass

from kn_ontology.contracts.coverage import (
    CoverageReport,
    CoverageReview,
    Disposition,
    Finding,
    Status,
    finding_id,
)


@dataclass(frozen=True, slots=True)
class CoverageChange:
    expectation_id: str
    before: Status
    after: Status
    before_id: str
    after_id: str


def review_queue(report: CoverageReport) -> tuple[Finding, ...]:
    """Findings requiring attention, in the evaluation report's triage order."""
    return tuple(row for row in report.findings if row.status not in {"covered", "out-of-scope"})


def compare_coverage(before: CoverageReport, after: CoverageReport) -> tuple[CoverageChange, ...]:
    """List status transitions in two reports for the same profile and logical audience."""
    old, new = before.basis, after.basis
    if (old.collection, old.scope, old.profile_digest) != (
        new.collection,
        new.scope,
        new.profile_digest,
    ):
        raise ValueError("coverage comparison requires the same collection, scope, and profile")
    earlier = {row.expectation.expectation_id: row for row in before.findings}
    later = {row.expectation.expectation_id: row for row in after.findings}
    if {key: row.expectation for key, row in earlier.items()} != {
        key: row.expectation for key, row in later.items()
    }:
        raise ValueError("coverage reports contain different expectations")
    return tuple(
        CoverageChange(
            key,
            earlier[key].status,
            later[key].status,
            finding_id(old, earlier[key]),
            finding_id(new, later[key]),
        )
        for key in sorted(earlier)
        if earlier[key].status != later[key].status
    )


def adjudicate(
    report: CoverageReport,
    expectation_id: str,
    *,
    disposition: Disposition,
    reviewer: str,
    reason: str,
    decided_at: str,
) -> CoverageReview:
    """Make a review record tied to a specific finding and its original evaluation basis."""
    for finding in report.findings:
        if finding.expectation.expectation_id == expectation_id:
            return CoverageReview(
                basis=report.basis,
                finding=finding,
                finding_id=finding_id(report.basis, finding),
                disposition=disposition,
                reviewer=reviewer,
                reason=reason,
                decided_at=decided_at,
            )
    raise ValueError(f"unknown coverage expectation: {expectation_id}")
