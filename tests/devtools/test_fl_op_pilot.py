"""Acceptance and row-level failure tests for the offline fl-op handoff."""

import json
import subprocess
import sys
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest

from kn_ontology.contracts.anchors import AnchorDiagnostic
from kn_ontology.contracts.base import JsonObject
from kn_ontology.contracts.snapshot import canonical_digest
from kn_ontology.devtools.fl_op.archive import BINDING, COLLECTION, read_archive
from kn_ontology.devtools.fl_op.project import Projection, project, resolver
from kn_ontology.devtools.fl_op.run import Explanation, RevisionExplanation, run
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "fl-op"


@pytest.fixture
def archive_dir(tmp_path: Path) -> Path:
    return copytree(FIXTURE, tmp_path / "native")


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=True) + "\n", encoding="ascii")


def _replace_native(root: Path, kind: str, new: JsonObject, index: int = 1) -> None:
    path = root / BINDING
    binding = json.loads(path.read_bytes())
    entry = binding["revisions"][index][kind]
    artifact = root / entry["path"]
    _write(artifact, new)
    entry["sha256"] = sha256(artifact.read_bytes()).hexdigest()
    _write(path, binding)


def _pack_snapshot(root: Path, change: Callable[[JsonObject], None]) -> None:
    plan = json.loads((root / "revisions/001/plan.json").read_bytes())
    snapshot = json.loads((root / "revisions/001/snapshot.json").read_bytes())
    change(snapshot)
    excluded = {"snapshot_hash", "snapshot_id", "generated_at", "schema_version"}
    native = {key: value for key, value in snapshot.items() if key not in excluded}
    snapshot["snapshot_hash"] = plan["snapshot_hash"] = canonical_digest(
        {"namespace": "snapshot", "namespace_version": "1", "payload": native}
    )
    _replace_native(root, "snapshot", snapshot)
    _replace_native(root, "plan", plan)


def _project(root: Path, tmp_path: Path) -> Projection:
    archive = read_archive(root)
    row = archive.revisions[-1]
    store = LocalSnapshotPublisher(tmp_path / "store")
    return project(
        row,
        archive.binding.scenario_id,
        archive.binding.task_id,
        store.publish(COLLECTION, [row.source]),
        store,
    )


def _native_ids(view: RevisionExplanation) -> dict[str, str]:
    return {row.object_id: row.native_id for row in view.objects}


def _resources(view: RevisionExplanation) -> set[str]:
    ids = _native_ids(view)
    return {
        ids[claim.value.object_id]
        for claim in view.statements
        if claim.property == "assigned-resource" and claim.value.kind == "object"
    }


def test_archive_revisions_explain_assignment_condition_quantity_and_time(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(out, FIXTURE)["passed"]
    explanation = Explanation.model_validate_json((out / "explanation.json").read_bytes())
    before, after = explanation.revisions
    assert before.effective.end == after.effective.start == "2026-04-08T07:45:00Z"
    assert _resources(before) == {"Excavator.A", "bucket-01", "operator-01"}
    assert _resources(after) == {"Excavator.B", "bucket-01", "operator-01"}
    for row in (before, after):
        assert row.source_id == "fl-op:swale-earthworks"
        assert all(ref.reference.revision_id == row.source_revision_id for ref in row.evidence)
    after_ids = _native_ids(after)
    condition = next(
        row
        for row in after.statements
        if row.property == "resource-status" and after_ids[row.subject] == "Excavator.A"
    )
    assert condition.value.kind == "literal" and condition.value.value == "unavailable"
    assert {row.selector.field for row in condition.evidence if row.selector.kind == "record"} == {
        "status",
        "valid_from",
        "valid_to",
        "evidence",
    }


def test_planned_and_observed_volume_have_distinct_time_bases(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(out, FIXTURE)["passed"]
    last = Explanation.model_validate_json((out / "explanation.json").read_bytes()).revisions[-1]
    volume = {
        row.qualifier("status"): row
        for row in last.statements
        if row.property == "earthwork-volume"
    }
    observed, planned = volume["observed"], volume["planned"]
    assert observed.value.kind == planned.value.kind == "literal"
    assert (observed.value.value, planned.value.value) == (17.25, 18.0)
    assert observed.value.unit == planned.value.unit == "m3"
    assert observed.qualifier("observed-at") == "2026-04-08T07:35:00Z"
    assert observed.recorded_at == "2026-04-08T07:40:00Z"
    assert observed.effective is None
    assert planned.effective and planned.effective.start == "2026-04-08T08:00:00Z"


@pytest.mark.parametrize("unit", ["kg", ""])
def test_bad_measurement_unit_refuses_only_observation(
    archive_dir: Path, tmp_path: Path, unit: str
) -> None:
    _pack_snapshot(archive_dir, lambda snap: snap["observations"][0].update(unit=unit))
    result = _project(archive_dir, tmp_path)
    assert [row.code for row in result.profile.diagnostics] == ["unit"]
    claims = [row.statement for row in result.profile.record.statements]
    assert all(row.qualifier("status") != "observed" for row in claims)
    assert sum(row.property == "assigned-resource" for row in claims) == 3


def test_unknown_resource_refuses_one_assignment_endpoint(
    archive_dir: Path, tmp_path: Path
) -> None:
    plan = json.loads((archive_dir / "revisions/001/plan.json").read_bytes())
    plan["assignments"][0]["asset_ids"][0] = "Asset.Missing"
    _replace_native(archive_dir, "plan", plan)
    result = _project(archive_dir, tmp_path)
    assert [row.code for row in result.anchor_diagnostics] == ["unknown-record"]
    assert "asset/Asset.Missing" in result.anchor_diagnostics[0].detail
    assert (
        sum(
            row.statement.property == "assigned-resource"
            for row in result.profile.record.statements
        )
        == 2
    )


def test_observation_postdating_snapshot_cannot_leak(archive_dir: Path, tmp_path: Path) -> None:
    _pack_snapshot(
        archive_dir,
        lambda snap: snap["observations"][0].update(
            ingested_at="2026-04-08T07:46:00Z",
        ),
    )
    result = _project(archive_dir, tmp_path)
    assert [row.code for row in result.input_findings] == ["observation-after-snapshot"]
    assert all(
        row.statement.qualifier("status") != "observed" for row in result.profile.record.statements
    )


def test_scenarios_isolate_even_identical_native_rows(archive_dir: Path, tmp_path: Path) -> None:
    original = read_archive(archive_dir)
    declaration = json.loads((archive_dir / BINDING).read_bytes())
    declaration["scenario_id"] = "separate-swale"
    _write(archive_dir / BINDING, declaration)
    other = read_archive(archive_dir)
    a, b = original.revisions[-1], other.revisions[-1]
    assert a.plan == b.plan and a.snapshot == b.snapshot
    store = LocalSnapshotPublisher(tmp_path / "store")
    both = store.publish(COLLECTION, [a.source, b.source])
    left = project(a, original.binding.scenario_id, original.binding.task_id, both, store)
    right = project(b, other.binding.scenario_id, other.binding.task_id, both, store)
    assert {row.object_id for row in left.objects}.isdisjoint(
        row.object_id for row in right.objects
    )
    result = resolver(other.binding.scenario_id, both, store).resolve(left.anchors[0].reference)
    assert isinstance(result, AnchorDiagnostic) and result.code == "access-denied"


def test_refuses_native_digest_mismatch(archive_dir: Path, tmp_path: Path) -> None:
    plan = archive_dir / "revisions/001/plan.json"
    plan.write_bytes(plan.read_bytes() + b" ")
    out = tmp_path / "out"
    with pytest.raises(ValueError, match=r"plan.*digest"):
        run(out, archive_dir)
    assert not out.exists()


def test_refuses_plan_rebound_to_another_snapshot(archive_dir: Path) -> None:
    binding = json.loads((archive_dir / BINDING).read_bytes())
    binding["revisions"][1]["snapshot"] = binding["revisions"][0]["snapshot"]
    _write(archive_dir / BINDING, binding)
    with pytest.raises(ValueError, match="does not cite the supplied canonical snapshot"):
        read_archive(archive_dir)


def test_invalid_assignment_window_keeps_independent_evidence(
    archive_dir: Path, tmp_path: Path
) -> None:
    plan = json.loads((archive_dir / "revisions/001/plan.json").read_bytes())
    assignment = plan["assignments"][0]
    assignment["planned_finish"] = assignment["planned_start"]
    _replace_native(archive_dir, "plan", plan)
    result = _project(archive_dir, tmp_path)
    assert [row.code for row in result.input_findings] == ["invalid-assignment-window"]
    assert {row.statement.property for row in result.profile.record.statements} == {
        "corrective-action",
        "resource-status",
        "earthwork-volume",
    }
    assert all(
        row.statement.qualifier("status") != "planned" for row in result.profile.record.statements
    )


def test_portable_consumer_opens_the_archive_and_detects_changed_claim(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(out, FIXTURE)["passed"]
    report = tmp_path / "consumer.json"
    cmd = [sys.executable, str(FIXTURE / "verify_exchange.py"), str(out), "--report", str(report)]
    subprocess.run(cmd, check=True)
    assert json.loads(report.read_bytes())["checked_evidence_fields"] == 43

    path = out / "explanation.json"
    payload = json.loads(path.read_bytes())
    measurement = next(
        row
        for row in payload["revisions"][1]["statements"]
        if row["property"] == "earthwork-volume" and row["effective"] is None
    )
    measurement["value"]["value"] = 19.0
    _write(path, payload)
    refused = subprocess.run(cmd, check=False, capture_output=True, text=True)
    assert refused.returncode != 0
    assert "volume differs" in refused.stderr
