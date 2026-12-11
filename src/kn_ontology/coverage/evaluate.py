"""Evaluate explicit coverage expectations over the same admission rules as knowledge maps."""

from collections import defaultdict

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.coverage import (
    CoverageBasis,
    CoverageProfile,
    CoverageReport,
    CoverageScope,
    Expectation,
    Finding,
    Status,
)
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.contracts.profiles import DomainProfile, profile_ref
from kn_ontology.contracts.snapshot import SourceSnapshot, canonical_digest
from kn_ontology.contracts.statement_set import ReviewedStatement, StatementSet
from kn_ontology.coverage.criteria import CoverageEvidence, Observation, validate_rule
from kn_ontology.maps.scope import admit_inputs
from kn_ontology.passages.search import PassageIndex
from kn_ontology.profiles.conflicts import ACTIVE_STATES, find_conflicts

_NEXT: dict[Status, str] = {
    "conflicting": "Review the incompatible statements and their scope.",
    "unresolved-identity": "Compare the original references and review the identity.",
    "weak": "Verify the candidate evidence or acquire stronger evidence.",
    "missing": "Review the expectation and look for another source in scope.",
    "unknown-input": "Recover the missing input or confirm completeness.",
    "covered": "Retain the supporting evidence.",
    "out-of-scope": "Revisit if the applicability tags change.",
}
_PRIORITY = {status: priority for priority, status in enumerate(_NEXT)}


def _finding(expectation: Expectation, basis: CoverageBasis, evidence: CoverageEvidence) -> Finding:
    if set(expectation.required_tags) <= set(basis.scope.tags):
        result = evidence.observe(expectation)
    else:
        result = Observation(
            "out-of-scope", "The scope does not supply the required applicability tags."
        )
    status, reason = result.status, result.reason
    if status is None:
        status = "missing"
        if basis.completeness == "partial":
            status = "unknown-input"
            reason += " Incomplete scoped input prevents an absence finding."
    keys = sorted({reference_id(ref) for ref in result.refs})
    return Finding(
        expectation=expectation,
        status=status,
        reason=reason,
        next_step=_NEXT[status],
        evidence=tuple(evidence.scope.evidence[key] for key in keys),
        record_ids=result.record_ids,
    )


def _rank(row: Finding) -> tuple[bool, int, int, int, str]:
    return (
        row.status in {"covered", "out-of-scope"},
        -row.expectation.relevance,
        _PRIORITY[row.status],
        -len(row.evidence),
        row.expectation.expectation_id,
    )


def evaluate_coverage(
    snapshot: SourceSnapshot,
    catalog: PassageCatalog,
    domain: DomainProfile,
    record: StatementSet,
    profile: CoverageProfile,
    scope: CoverageScope,
) -> CoverageReport:
    """Evaluate the current admitted catalog against a pinned profile and audience scope."""
    if profile_ref(domain) != profile.domain or record.profile != profile.domain:
        raise ValueError("coverage profile, statement set, and domain pin must match")
    for expectation in profile.expectations:
        validate_rule(expectation, domain)
    admitted = admit_inputs(snapshot, catalog, record)
    claims: dict[tuple[str, str], list[ReviewedStatement]] = defaultdict(list)
    for row in admitted.claims.values():
        if row.state in ACTIVE_STATES:
            claims[admitted.concept(row.statement.subject), row.statement.property].append(row)
    conflicts = find_conflicts(
        domain,
        (row.statement for row in admitted.claims.values()),
        {key: row.state for key, row in admitted.claims.items()},
        admitted.groups,
    )
    basis = CoverageBasis(
        collection=catalog.collection,
        snapshot_id=snapshot.snapshot_id,
        scope=scope,
        declared_completeness=catalog.declared_completeness,
        completeness="partial" if catalog.diagnostics else catalog.declared_completeness,
        profile_digest=canonical_digest(profile.model_dump(mode="json")),
        catalog_digest=canonical_digest(catalog.model_dump(mode="json")),
    )
    evidence = CoverageEvidence(
        admitted,
        PassageIndex(catalog),
        sum(len(part.passages) for part in catalog.partitions),
        domain,
        claims,
        conflicts,
    )
    findings = (_finding(row, basis, evidence) for row in profile.expectations)
    return CoverageReport(basis=basis, findings=tuple(sorted(findings, key=_rank)))
