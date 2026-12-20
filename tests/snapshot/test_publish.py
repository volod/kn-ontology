"""The local publisher keeps history readable through edits, failures, retries, and tampering."""

import json
from pathlib import Path

import pytest

from kn_ontology.layout import ONTOLOGY_RELATIVE
from kn_ontology.snapshot import publish
from kn_ontology.snapshot.build import SnapshotError, SnapshotIntegrityError, snapshot_bytes
from kn_ontology.snapshot.publish import CURRENT_NAME, LocalSnapshotPublisher
from kn_ontology.testing.snapshots import (
    PLANTED_COLLECTION,
    PRIMARY_SOURCE_ID,
    planted_snapshot_inputs,
)
from tests.keys.fixtures import example

BODY = "passages/pulse-body.md"


def _primary(publisher: LocalSnapshotPublisher, snapshot_id: str) -> object:
    snapshot = publisher.snapshot(snapshot_id)
    return next(row for row in snapshot.sources if row.source_id == PRIMARY_SOURCE_ID)


def test_an_edit_publishes_a_new_revision_and_the_old_artifact_stays_readable(
    tmp_path: Path,
) -> None:
    publisher = LocalSnapshotPublisher(tmp_path)
    assert publisher.current() is None and publisher.history() == []
    first = publisher.publish(PLANTED_COLLECTION, planted_snapshot_inputs())
    (revised,) = planted_snapshot_inputs(revised=True)[:1]
    second = publisher.publish(PLANTED_COLLECTION, [revised], completeness="partial")

    assert publisher.current() == second
    assert [row.snapshot_id for row in publisher.history()] == [
        second.snapshot_id,
        first.snapshot_id,
    ]
    old = next(row for row in first.sources if row.source_id == PRIMARY_SOURCE_ID)
    new = next(row for row in second.sources if row.source_id == PRIMARY_SOURCE_ID)
    assert old.revision_id != new.revision_id
    assert publisher.artifact(new, BODY).endswith(b"Pulse probe is a type of Timing module.\n")
    assert b"Timing module.\nPulse" not in publisher.artifact(old, BODY)
    assert json.loads(publisher.artifact(old, ONTOLOGY_RELATIVE))["source_sha256"]
    manifest = tmp_path / "manifests" / f"{second.snapshot_id}.json"
    assert manifest.read_bytes() == snapshot_bytes(second)


def test_a_failure_before_publication_keeps_the_previous_snapshot_and_a_retry_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publisher = LocalSnapshotPublisher(tmp_path)
    first = publisher.publish(PLANTED_COLLECTION, planted_snapshot_inputs())
    real_write = publish._write_atomic

    def fail_on_pointer(path: Path, data: bytes) -> None:
        if path.name == CURRENT_NAME:
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(publish, "_write_atomic", fail_on_pointer)
    revised = planted_snapshot_inputs(revised=True)
    with pytest.raises(OSError, match="disk full"):
        publisher.publish(PLANTED_COLLECTION, revised)
    assert publisher.current() == first
    old = next(row for row in first.sources if row.source_id == PRIMARY_SOURCE_ID)
    assert publisher.artifact(old, BODY).startswith(b"# Pulse probe\n")
    assert not list(tmp_path.rglob("*.tmp"))

    monkeypatch.setattr(publish, "_write_atomic", real_write)
    retried = publisher.publish(PLANTED_COLLECTION, revised)
    assert publisher.current() == retried and retried.base == first.snapshot_id
    clean = LocalSnapshotPublisher(tmp_path / "clean")
    clean.publish(PLANTED_COLLECTION, planted_snapshot_inputs())
    assert snapshot_bytes(clean.publish(PLANTED_COLLECTION, revised)) == snapshot_bytes(retried)


def test_refused_input_writes_nothing(tmp_path: Path) -> None:
    publisher = LocalSnapshotPublisher(tmp_path)
    primary, _ = planted_snapshot_inputs()
    with pytest.raises(SnapshotError, match="duplicate source key"):
        publisher.publish(PLANTED_COLLECTION, [primary, primary])
    assert not any(tmp_path.iterdir())


def test_altered_or_missing_evidence_is_reported_on_read(tmp_path: Path) -> None:
    publisher = LocalSnapshotPublisher(tmp_path)
    first = publisher.publish(PLANTED_COLLECTION, planted_snapshot_inputs())
    source = first.sources[0]
    row = source.artifacts[0]
    stored = tmp_path / "objects" / row.sha256[:2] / row.sha256
    stored.write_bytes(stored.read_bytes() + b"tampered")
    with pytest.raises(SnapshotIntegrityError, match="altered"):
        publisher.artifact(source, row.path)
    stored.unlink()
    with pytest.raises(SnapshotIntegrityError, match="missing"):
        publisher.artifact(source, row.path)
    with pytest.raises(SnapshotError, match="has no artifact"):
        publisher.artifact(source, "passages/absent.md")

    manifest = tmp_path / "manifests" / f"{first.snapshot_id}.json"
    edited = json.loads(manifest.read_bytes())
    edited["provenance"] = [{"kind": "other", "name": "inserted", "version": "1"}]
    manifest.write_text(json.dumps(edited), encoding="ascii")
    with pytest.raises(SnapshotIntegrityError, match="snapshot ID does not match"):
        publisher.current()
    with pytest.raises(SnapshotError, match="not a snapshot ID"):
        publisher.snapshot("../CURRENT")
    other = example("snap")
    with pytest.raises(SnapshotIntegrityError, match="manifest is missing"):
        publisher.snapshot(other)
    (tmp_path / "manifests" / f"{other}.json").write_bytes(snapshot_bytes(first))
    with pytest.raises(SnapshotIntegrityError, match=f"holds {first.snapshot_id}"):
        publisher.snapshot(other)
