"""Acceptance and failure-path tests for the archived ss-video handoff."""

import json
from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest

from kn_ontology.contracts.anchors import MediaEvidence, Timebase
from kn_ontology.contracts.statement_set import StatementSet
from kn_ontology.devtools.ss_video.archive import (
    BINDING,
    CLIP,
    COLLECTION,
    MANIFEST,
    PROPOSALS,
    TIMELINE,
    read_archive,
)
from kn_ontology.devtools.ss_video.project import VerifiedObservation, project
from kn_ontology.devtools.ss_video.run import run
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ss-video"


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=True) + "\n", encoding="ascii")


def _change_artifact(root: Path, name: str, data: bytes) -> None:
    (root / name).write_bytes(data)
    manifest = json.loads((root / MANIFEST).read_bytes())
    item = next(row for row in manifest["artifacts"] if row["path"] == name)
    item.update(bytes=len(data), sha256=f"sha256:{sha256(data).hexdigest()}")
    _write(root / MANIFEST, manifest)
    binding = json.loads((root / BINDING).read_bytes())
    binding["manifest_sha256"] = sha256((root / MANIFEST).read_bytes()).hexdigest()
    _write(root / BINDING, binding)


@pytest.fixture
def archive_dir(tmp_path: Path) -> Path:
    return copytree(FIXTURE, tmp_path / "native")


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("ss-video")
    result = run(out, FIXTURE, fixture=True)
    assert result["passed"]
    return out


def test_verified_event_resolves_and_proposal_stays_in_audit(output: Path) -> None:
    exported = json.loads((output / "verified.json").read_bytes())
    assert len(exported) == 1
    row = VerifiedObservation.model_validate(exported[0])
    assert row.producer_track_id == "Track.07"
    assert row.producer_event_id == "evt-tile-enters"
    assert row.seek == MediaEvidence(
        kind="media",
        stream="0",
        start=30030,
        end=60060,
        timebase=Timebase(numerator=1, denominator=30000),
    )
    audit = StatementSet.model_validate_json((output / "statements.json").read_bytes())
    verified = next(item.statement for item in audit.statements if item.state == "accepted")
    proposed = next(item.statement for item in audit.statements if item.state == "proposed")
    assert row.scoped_track_id == verified.subject == proposed.subject
    assert row.statement_id == verified.statement_id
    assert set(ref.artifact for ref in verified.evidence) == {CLIP, TIMELINE}
    assert b"audit-proposal-lift" in (output / "statements.json").read_bytes()
    assert b"proposal-lift" not in (output / "verified.json").read_bytes()


def test_read_only_archive_replay_preserves_artifacts_and_reports_failures(
    output: Path,
    tmp_path: Path,
) -> None:
    original = read_archive(FIXTURE, encoded_clip=True)
    copied = read_archive(output / "archive")
    assert original == copied
    replay = tmp_path / "replay"
    assert run(replay, output / "archive")["passed"]
    for name in ("verified.json", "statements.json", "anchors.json", "diagnostic-controls.json"):
        assert (output / name).read_bytes() == (replay / name).read_bytes()
    controls = json.loads((output / "diagnostic-controls.json").read_bytes())
    assert {name: row["code"] for name, row in controls.items()} == {
        "missing-timebase": "missing-timebase",
        "wrong-stream": "unknown-stream",
        "wrong-revision": "unknown-revision",
        "interval-past-end": "out-of-range",
    }
    assert read_archive(output / "archive") == original
    with pytest.raises(ValueError, match="not empty"):
        run(replay, output / "archive")


def test_old_rows_cannot_be_bound_to_a_different_source_revision(
    archive_dir: Path,
    tmp_path: Path,
) -> None:
    original = read_archive(archive_dir, encoded_clip=True)
    timeline = json.loads((archive_dir / TIMELINE).read_bytes())
    timeline["events"][0]["summary"] += " Revised summary."
    _change_artifact(archive_dir, TIMELINE, json.dumps(timeline).encode("ascii"))
    updated = read_archive(archive_dir, encoded_clip=True)
    store = LocalSnapshotPublisher(tmp_path / "store")
    before = store.publish(COLLECTION, [original.source])
    after = store.publish(COLLECTION, [updated.source])
    stale = project(original, after, store)
    assert not stale.verified and not stale.statements.record.statements
    assert {item.code for item in stale.anchor_diagnostics} == {"unknown-revision"}
    old_track = project(original, before, store).verified[0].scoped_track_id
    assert old_track != project(updated, after, store).verified[0].scoped_track_id


def test_missing_stream_clock_blocks_projection(archive_dir: Path, tmp_path: Path) -> None:
    binding = json.loads((archive_dir / BINDING).read_bytes())
    del binding["timebase"]
    _write(archive_dir / BINDING, binding)
    archive = read_archive(archive_dir, encoded_clip=True)
    store = LocalSnapshotPublisher(tmp_path / "store")
    result = project(archive, store.publish(COLLECTION, [archive.source]), store)
    assert not result.verified and not result.statements.record.statements
    assert {row.code for row in result.anchor_diagnostics} == {"stream-without-timebase"}


def test_out_of_range_proposal_does_not_hide_verified_event(
    archive_dir: Path,
    tmp_path: Path,
) -> None:
    rows = [json.loads(line) for line in (archive_dir / PROPOSALS).read_text().splitlines()]
    rows[-1]["end_sec"] = 4.0
    _change_artifact(
        archive_dir, PROPOSALS, ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
    )
    archive = read_archive(archive_dir, encoded_clip=True)
    store = LocalSnapshotPublisher(tmp_path / "store")
    result = project(archive, store.publish(COLLECTION, [archive.source]), store)
    assert len(result.verified) == 1
    assert [row.state for row in result.statements.record.statements] == ["accepted"]
    assert [row.code for row in result.anchor_diagnostics] == ["out-of-range"]


def test_projection_orders_events_and_rounds_subtick_bounds(
    archive_dir: Path,
    tmp_path: Path,
) -> None:
    timeline = json.loads((archive_dir / TIMELINE).read_bytes())
    event = timeline["events"][0]
    timeline["events"] = [
        {
            **event,
            "event_id": f"evt-{offset}",
            "start_sec": 1.00101 + offset / 10,
            "end_sec": 2.00201 + offset / 10,
        }
        for offset in reversed(range(6))
    ]
    _change_artifact(archive_dir, TIMELINE, json.dumps(timeline).encode("ascii"))
    archive = read_archive(archive_dir, encoded_clip=True)
    store = LocalSnapshotPublisher(tmp_path / "store")
    rows = project(archive, store.publish(COLLECTION, [archive.source]), store).verified
    assert [row.seek.start for row in rows] == [30030 + offset * 3000 for offset in range(6)]
    assert rows[0].seek.end == 60061


def test_refuses_tampered_producer_artifact(archive_dir: Path, tmp_path: Path) -> None:
    path = archive_dir / TIMELINE
    payload = path.read_bytes()
    path.write_bytes(payload.replace(b"amber", b"green"))
    out = tmp_path / "out"
    with pytest.raises(ValueError, match=r"timeline.json.*digest"):
        run(out, archive_dir, fixture=True)
    assert not out.exists()


def test_proposal_log_cannot_promote_a_claim_into_verified_view(
    archive_dir: Path,
    tmp_path: Path,
) -> None:
    rows = [json.loads(line) for line in (archive_dir / PROPOSALS).read_text().splitlines()]
    rows[-1]["verification_status"] = "accepted"
    _change_artifact(
        archive_dir, PROPOSALS, ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
    )
    archive = read_archive(archive_dir, encoded_clip=True)
    store = LocalSnapshotPublisher(tmp_path / "store")
    result = project(archive, store.publish(COLLECTION, [archive.source]), store)
    assert len(result.verified) == 1
    assert [row.state for row in result.statements.record.statements] == ["accepted"]
