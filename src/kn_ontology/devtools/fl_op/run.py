"""Replay pinned fl-op plans and export a read-only, portable evidence explanation."""

import argparse
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from kn_ontology.contracts.anchors import (
    AnchorDiagnostic,
    EvidenceAnchor,
    EvidenceReference,
    RecordSelector,
)
from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.profiles import ProfileRef, profile_ref
from kn_ontology.contracts.snapshot import ProvenanceEntry, SourceSnapshot
from kn_ontology.contracts.statements import (
    LiteralValue,
    Statement,
    StatementBody,
    TimeInterval,
    make_statement,
)
from kn_ontology.devtools.fl_op.archive import (
    BINDING,
    COLLECTION,
    PLAN,
    PRODUCER_COMMIT,
    SNAPSHOT,
    Archive,
    Pair,
    Revision,
    read_archive,
)
from kn_ontology.devtools.fl_op.claims import VOLUME_METRIC
from kn_ontology.devtools.fl_op.project import PROFILE, Projection, ScopedObject, project, resolver
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

LOGGER = logging.getLogger(__name__)


class RevisionExplanation(StrictRow):
    plan_id: str
    origin_plan_id: str
    plan_revision_id: str
    parent_revision_id: str | None
    producer_snapshot_id: str
    producer_snapshot_hash: str
    generated_at: str
    effective: TimeInterval
    archive: Pair
    source_id: str
    source_revision_id: str
    snapshot_id: str
    objects: tuple[ScopedObject, ...]
    statements: tuple[Statement, ...]
    evidence: tuple[EvidenceAnchor, ...]


class Explanation(StrictRow):
    schema_version: Literal["kn-ontology.fl-op-plan-explanation.v1"] = (
        "kn-ontology.fl-op-plan-explanation.v1"
    )
    producer_commit: str
    scenario_id: str
    task_id: str
    profile: ProfileRef
    revisions: tuple[RevisionExplanation, ...]


def _save_archive(root: Path, archive: Archive) -> None:
    root.mkdir()
    (root / BINDING).write_bytes(archive.declaration)
    for revision in archive.revisions:
        paths = {PLAN: revision.pair.plan.path, SNAPSHOT: revision.pair.snapshot.path}
        for item in revision.source.artifacts:
            target = root / paths[item.path]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(item.data)


def _explain(
    revision: Revision, snapshot: SourceSnapshot, projected: Projection
) -> RevisionExplanation:
    plan = revision.plan
    return RevisionExplanation(
        plan_id=plan.plan_id,
        origin_plan_id=plan.origin_plan_id,
        plan_revision_id=plan.revision_id,
        parent_revision_id=plan.parent_revision_id,
        producer_snapshot_id=plan.snapshot_id,
        producer_snapshot_hash=plan.snapshot_hash,
        generated_at=plan.generated_at,
        effective=TimeInterval(start=plan.effective_from, end=plan.effective_to),
        archive=revision.pair,
        source_id=revision.revision.source_id,
        source_revision_id=revision.revision.revision_id,
        snapshot_id=snapshot.snapshot_id,
        objects=projected.objects,
        statements=tuple(row.statement for row in projected.profile.record.statements),
        evidence=projected.anchors,
    )


def _build(
    archive: Archive, snapshots: list[SourceSnapshot], store: LocalSnapshotPublisher
) -> tuple[Explanation, list[Projection]]:
    declaration = archive.binding
    explanations, projections = [], []
    for row, snapshot in zip(archive.revisions, snapshots, strict=True):
        projected = project(row, declaration.scenario_id, declaration.task_id, snapshot, store)
        projections.append(projected)
        explanations.append(_explain(row, snapshot, projected))
    return Explanation(
        producer_commit=declaration.producer_commit,
        scenario_id=declaration.scenario_id,
        task_id=declaration.task_id,
        profile=profile_ref(PROFILE),
        revisions=tuple(explanations),
    ), projections


def _bad_unit(projection: Projection, seed: Statement) -> list[dict[str, object]]:
    body = StatementBody.model_validate(seed.model_dump(exclude={"statement_id"}))
    assert isinstance(body.value, LiteralValue)
    invalid = make_statement(
        body.model_copy(
            update={
                "value": LiteralValue(kind="literal", value=body.value.value, unit="kg"),
            }
        )
    )
    report = build_statement_set(PROFILE, projection.profile.record.objects, [invalid])
    return [row.model_dump(mode="json") for row in report.diagnostics]


def _control(
    view: Explanation,
    projections: list[Projection],
    snapshot: SourceSnapshot,
    store: LocalSnapshotPublisher,
) -> tuple[dict[str, object], bool]:
    last = view.revisions[-1]
    quantity = next((row for row in last.statements if row.property == VOLUME_METRIC), None)
    if not last.evidence or quantity is None:
        return {}, True
    seed = next(row.reference for row in last.evidence if row.reference.artifact == SNAPSHOT)
    reference = EvidenceReference(
        source_id=seed.source_id,
        revision_id=seed.revision_id,
        artifact=seed.artifact,
        artifact_sha256=seed.artifact_sha256,
        selector=RecordSelector(kind="record", key="unregistered/pilot-control", field="status"),
    )
    absent = resolver(view.scenario_id, snapshot, store).resolve(reference)
    denied = resolver(view.scenario_id + "-control", snapshot, store).resolve(seed)
    units = _bad_unit(projections[-1], quantity)
    checks = (
        isinstance(absent, AnchorDiagnostic) and absent.code == "unknown-record",
        isinstance(denied, AnchorDiagnostic) and denied.code == "access-denied",
        [row["code"] for row in units] == ["unit"],
    )
    return {
        "unknown-record": absent.model_dump(mode="json"),
        "cross-scenario": denied.model_dump(mode="json"),
        "wrong-unit": units,
    }, all(checks)


def _diagnostics(
    explanation: Explanation, projections: list[Projection]
) -> list[dict[str, object]]:
    return [
        {
            "plan_revision_id": revision.plan_revision_id,
            "anchors": [row.model_dump(mode="json") for row in result.anchor_diagnostics],
            "profile": [row.model_dump(mode="json") for row in result.profile.diagnostics],
            "inputs": [asdict(row) for row in result.input_findings],
        }
        for revision, result in zip(explanation.revisions, projections, strict=True)
    ]


def run(out: Path, input_dir: Path) -> dict[str, object]:
    if out.resolve().is_relative_to(input_dir.resolve()):
        raise ValueError("output folder must be outside the producer archive")
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    archive = read_archive(input_dir)
    out.mkdir(parents=True, exist_ok=True)
    copied = out / "archive"
    _save_archive(copied, archive)
    store = LocalSnapshotPublisher(out / "store")
    provenance = [ProvenanceEntry(kind="other", name="fl-op", version=PRODUCER_COMMIT)]
    snapshots = [
        store.publish(COLLECTION, [row.source], provenance=provenance) for row in archive.revisions
    ]
    explanation, projections = _build(archive, snapshots, store)
    output = json_bytes(explanation.model_dump(mode="json"))
    (out / "explanation.json").write_bytes(output)
    (out / "profile.json").write_bytes(json_bytes(PROFILE.model_dump(mode="json")))
    (out / "diagnostics.json").write_bytes(json_bytes(_diagnostics(explanation, projections)))
    controls, control_ok = _control(explanation, projections, snapshots[-1], store)
    (out / "diagnostic-controls.json").write_bytes(json_bytes(controls))

    replayed_archive = read_archive(copied)
    from_store = [store.snapshot(row.snapshot_id) for row in snapshots]
    replay, replay_projections = _build(replayed_archive, from_store, store)
    checks = {
        "explanation_replay": Explanation.model_validate_json(output) == replay,
        "diagnostics_replay": projections == replay_projections,
        "digest_preservation": replayed_archive == archive
        and all(
            store.artifact(revision.revision, row.path) == row.data
            for revision in archive.revisions
            for row in revision.source.artifacts
        ),
        "diagnostic_controls": control_ok,
    }
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "scenario_id": explanation.scenario_id,
        "plan_revisions": [row.plan_revision_id for row in explanation.revisions],
        "statement_counts": [len(row.statements) for row in explanation.revisions],
        "producer_commit": PRODUCER_COMMIT,
    }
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
