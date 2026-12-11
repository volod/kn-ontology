"""Validate, review, and replay the two planted profiles' statements and report each outcome.

The store publishes the planted session, scene, and plan sources, so every planted evidence
reference names a real revision. Each profile's inputs build a statement set with the same
validator. The run checks every named input's expected state or diagnostic, the planted conflicts
and leads, and that every cited reference resolves. It saves the decisions through a review
store, which refuses the invalid one, and rebuilds from the stored log. It replays all inputs in
reverse order. ``--out DIR`` holds the store, ``<namespace>/`` with the profile, statement set,
diagnostics, and review log, and ``report.json``.
"""

import argparse
import json
import logging
from collections.abc import Sequence
from pathlib import Path

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.contracts.statement_set import StatementSet
from kn_ontology.profiles.build import (
    StatementReport,
    build_statement_set,
    diagnostics_bytes,
    statement_set_bytes,
)
from kn_ontology.profiles.review import read_statement_decisions, save_statement_decision
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.anchors import (
    PLAN_SOURCE_ID,
    SESSION_SOURCE_ID,
    planted_media_inputs,
    planted_policy,
    planted_resolvers,
)
from kn_ontology.testing.observation_statements import observation_inputs
from kn_ontology.testing.profiles import observation_profile, planted_scheme, transcript_profile
from kn_ontology.testing.review import FolderReviewStore
from kn_ontology.testing.session_statements import session_inputs
from kn_ontology.testing.statements import PlantedInputs

LOGGER = logging.getLogger(__name__)
REPORT_NAME = "report.json"
PROFILE_NAME = "profile.json"
STATEMENTS_NAME = "statements.json"
DIAGNOSTICS_NAME = "diagnostics.json"
PLANTED_COLLECTION = "planted:media"


def planted_inputs(out: Path) -> tuple[list[PlantedInputs], list[Scheme], EvidenceResolver]:
    """Both profiles' inputs over a freshly published store, the scheme, and a resolver."""
    publisher = LocalSnapshotPublisher(out / "store")
    snapshot = publisher.publish(PLANTED_COLLECTION, planted_media_inputs())
    revisions: dict[str, SourceRevision] = {row.source_id: row for row in snapshot.sources}
    scheme = planted_scheme(_folder(out / "scheme"))
    transcript = transcript_profile(scheme.metadata)
    inputs = [
        session_inputs(transcript, revisions[SESSION_SOURCE_ID]),
        observation_inputs(observation_profile(), revisions[PLAN_SOURCE_ID], transcript),
    ]
    resolver = EvidenceResolver(publisher.history(), publisher, planted_resolvers(), planted_policy)
    return inputs, [scheme], resolver


def build(
    planted: PlantedInputs, schemes: Sequence[Scheme], *, reverse: bool = False
) -> StatementReport:
    step = -1 if reverse else 1
    return build_statement_set(
        planted.profile,
        planted.objects[::step],
        list(planted.statements.values())[::step],
        identities=list(planted.identities.values())[::step],
        decisions=planted.decisions[::step],
        schemes=schemes,
    )


def outcome_rows(planted: PlantedInputs, result: StatementReport) -> list[dict[str, object]]:
    """Each named input's expected and observed state or diagnostic code."""
    states = {row.statement.statement_id: row.state for row in result.record.statements}
    states |= {row.identity.identity_id: row.state for row in result.record.identities}
    codes = {row.target_id: row.code for row in result.diagnostics}
    rows: list[dict[str, object]] = []
    for name, expected in sorted(planted.expected.items()):
        key = planted.key(name)
        found: str = states.get(key) or codes.get(key) or "missing"
        rows.append(
            {"name": name, "expected": expected, "outcome": found, "matches": found == expected}
        )
    return rows


def profile_report(
    planted: PlantedInputs, schemes: Sequence[Scheme], resolver: EvidenceResolver, out: Path
) -> dict[str, object]:
    result = build(planted, schemes)
    replayed = build(planted, schemes, reverse=True)
    stored = _stored_rebuild(planted, schemes, out)
    record = result.record
    names = {planted.key(name): name for name in planted.statements}
    conflicts = sorted(
        tuple(sorted(names[key] for key in row.statements)) for row in record.conflicts
    )
    findings = {(row.code, row.target_id) for row in result.diagnostics}
    folder = _folder(out)
    (folder / PROFILE_NAME).write_bytes(json_bytes(planted.profile.model_dump(mode="json")))
    (folder / STATEMENTS_NAME).write_bytes(statement_set_bytes(record))
    (folder / DIAGNOSTICS_NAME).write_bytes(diagnostics_bytes(result.diagnostics))
    rows = outcome_rows(planted, result)
    unresolved = _unresolved(record, resolver)
    return {
        "namespace": planted.profile.namespace,
        "objects": len(record.objects),
        "statements": len(record.statements),
        "decisions": len(record.decisions),
        "identities": [
            {"members": row.identity.members, "basis": row.identity.basis, "state": row.state}
            for row in record.identities
        ],
        "conflicts": [list(pair) for pair in conflicts],
        "diagnostics": len(result.diagnostics),
        "cases": rows,
        "all_cases_match": all(row["matches"] for row in rows),
        "conflicts_match": conflicts == sorted(tuple(sorted(pair)) for pair in planted.conflicts),
        "findings_match": all(tuple(row) in findings for row in planted.findings),
        "evidence_resolves": not unresolved,
        "unresolved_references": unresolved,
        "replay_identical": _bytes(result) == _bytes(replayed),
        "stored_log_identical": statement_set_bytes(record) == statement_set_bytes(stored.record),
    }


def report(out: Path) -> dict[str, object]:
    inputs, schemes, resolver = planted_inputs(out)
    profiles = [
        profile_report(planted, schemes, resolver, out / planted.profile.namespace)
        for planted in inputs
    ]
    checks = (
        "all_cases_match",
        "conflicts_match",
        "findings_match",
        "evidence_resolves",
        "replay_identical",
        "stored_log_identical",
    )
    return {"profiles": profiles, "passed": all(row[key] for row in profiles for key in checks)}


def _stored_rebuild(
    planted: PlantedInputs, schemes: Sequence[Scheme], out: Path
) -> StatementReport:
    """Save each decision through the review store, as a reviewer would, and rebuild."""
    store = FolderReviewStore(out / "review")
    for decision in planted.decisions:
        with store.lock():
            try:
                save_statement_decision(store, decision)
            except ValueError as exc:
                LOGGER.info("Review store refused %s: %s", decision.decision_id, exc)
    stored = PlantedInputs(**{**planted.__dict__, "decisions": read_statement_decisions(store)})
    return build(stored, schemes)


def _unresolved(record: StatementSet, resolver: EvidenceResolver) -> list[str]:
    references = [ref for row in record.statements for ref in row.statement.evidence]
    references += [ref for row in record.objects for ref in row.evidence]
    result = resolver.resolve_all(references)
    return sorted({row.reference_id for row in result.diagnostics})


def _bytes(result: StatementReport) -> tuple[bytes, bytes]:
    return statement_set_bytes(result.record), diagnostics_bytes(result.diagnostics)


def _folder(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new folder for outputs")
    out = parser.parse_args().out
    if out.exists() and any(out.iterdir()):
        LOGGER.error("Output folder is not empty: %s", out)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    result = report(out)
    payload = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    (out / REPORT_NAME).write_text(payload, encoding="ascii")
    LOGGER.info("Wrote %s", out / REPORT_NAME)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
