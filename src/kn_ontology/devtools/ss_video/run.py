"""Replay an offline ss-video archive into verified observations and a statement audit."""

import argparse
import logging
from dataclasses import asdict
from pathlib import Path

from pydantic import TypeAdapter

from kn_ontology.anchors.resolve import AnchorDiagnostic, anchors_bytes, diagnostics_bytes
from kn_ontology.contracts.anchors import (
    EvidenceAnchor,
    EvidenceReference,
    MediaSelector,
    RecordEvidence,
)
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.snapshot import ProvenanceEntry
from kn_ontology.contracts.statement_set import StatementSet
from kn_ontology.devtools.ss_video.archive import (
    COLLECTION,
    PRODUCER_COMMIT,
    Archive,
    read_archive,
)
from kn_ontology.devtools.ss_video.project import (
    PROFILE,
    Projection,
    VerifiedObservation,
    project,
    resolver,
)
from kn_ontology.profiles.build import accepted_statements, statement_set_bytes
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

LOGGER = logging.getLogger(__name__)
_VERIFIED_ROWS = TypeAdapter(tuple[VerifiedObservation, ...])
_CONTROLS = {
    "missing-timebase": "missing-timebase",
    "wrong-stream": "unknown-stream",
    "wrong-revision": "unknown-revision",
    "interval-past-end": "out-of-range",
}


def _save_archive(folder: Path, archive: Archive) -> None:
    for row in archive.source.artifacts:
        path = folder / row.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(row.data)


def _check_resolution(
    archive: Archive,
    store: LocalSnapshotPublisher,
    projection: Projection,
) -> bool:
    current = store.current()
    assert current is not None
    evidence = resolver(archive, current, store)
    accepted = {row.statement_id: row for row in accepted_statements(projection.statements.record)}
    if accepted.keys() != {row.statement_id for row in projection.verified}:
        return False
    for row in projection.verified:
        media, native = evidence.resolve(row.media), evidence.resolve(row.producer_record)
        if not _same_evidence(row, media, native):
            return False
        statement = accepted[row.statement_id]
        if statement.subject != row.scoped_track_id or statement.property != row.relation:
            return False
    return True


def _same_evidence(
    row: VerifiedObservation,
    media: EvidenceAnchor | AnchorDiagnostic,
    native: EvidenceAnchor | AnchorDiagnostic,
) -> bool:
    return (
        isinstance(media, EvidenceAnchor)
        and media.evidence == row.seek
        and isinstance(native, EvidenceAnchor)
        and isinstance(native.evidence, RecordEvidence)
        and native.evidence.key == row.producer_event_id
    )


def _control_inputs(reference: EvidenceReference, archive: Archive) -> dict[str, dict[str, object]]:
    original = reference.model_dump(mode="json")
    selector = reference.selector
    assert isinstance(selector, MediaSelector)
    payload = selector.model_dump(mode="json")
    no_timebase = {key: value for key, value in payload.items() if key != "timebase"}
    binding = archive.binding
    assert binding.timebase is not None
    return {
        "missing-timebase": {**original, "selector": no_timebase},
        "wrong-stream": {**original, "selector": {**payload, "stream": f"absent-{binding.stream}"}},
        "wrong-revision": {**original, "revision_id": "rev-" + "0" * 64},
        "interval-past-end": {
            **original,
            "selector": {
                **payload,
                "timebase": binding.timebase.model_dump(mode="json"),
                "start": 0,
                "end": binding.duration + 1,
            },
        },
    }


def _controls(
    projection: Projection,
    archive: Archive,
    store: LocalSnapshotPublisher,
) -> tuple[dict[str, object], bool]:
    if not projection.verified:
        return {}, True
    current = store.current()
    assert current is not None
    evidence = resolver(archive, current, store)
    rows = _control_inputs(projection.verified[0].media, archive)
    outputs = {name: evidence.resolve(payload) for name, payload in rows.items()}
    return (
        {name: result.model_dump(mode="json") for name, result in outputs.items()},
        {
            name: result.code
            for name, result in outputs.items()
            if isinstance(result, AnchorDiagnostic)
        }
        == _CONTROLS,
    )


def run(out: Path, input_dir: Path, *, fixture: bool = False) -> dict[str, object]:
    if out.resolve().is_relative_to(input_dir.resolve()):
        raise ValueError("output folder must be outside the source archive")
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    archive = read_archive(input_dir, encoded_clip=fixture)
    _save_archive(out / "archive", archive)
    store = LocalSnapshotPublisher(out / "store")
    snapshot = store.publish(
        COLLECTION,
        [archive.source],
        provenance=[ProvenanceEntry(kind="other", name="ss-video", version=PRODUCER_COMMIT)],
    )
    result = project(archive, snapshot, store)
    verified = json_bytes([row.model_dump(mode="json") for row in result.verified])
    audit = statement_set_bytes(result.statements.record)
    (out / "verified.json").write_bytes(verified)
    (out / "statements.json").write_bytes(audit)
    (out / "profile.json").write_bytes(json_bytes(PROFILE.model_dump(mode="json")))
    evidence = resolver(archive, snapshot, store).resolve_all(
        reference
        for row in result.statements.record.statements
        for reference in row.statement.evidence
    )
    (out / "anchors.json").write_bytes(anchors_bytes(evidence.evidence))
    (out / "anchor-diagnostics.json").write_bytes(diagnostics_bytes(result.anchor_diagnostics))
    controls, expected_controls = _controls(result, archive, store)
    (out / "diagnostic-controls.json").write_bytes(json_bytes(controls))

    copied = read_archive(out / "archive")
    recalled = store.snapshot(snapshot.snapshot_id)
    replay = project(copied, recalled, store)
    checks = {
        "accepted_rows_resolve": _check_resolution(copied, store, replay),
        "verified_replay": _VERIFIED_ROWS.validate_json(verified) == replay.verified,
        "statement_replay": StatementSet.model_validate_json(audit) == replay.statements.record,
        "distinct_diagnostics": expected_controls,
        "archived_evidence_intact": not evidence.diagnostics and _intact(archive, copied, store),
    }
    if fixture:
        states = sorted(row.state for row in result.statements.record.statements)
        checks["fixture_verifier_disposition"] = (
            states == ["accepted", "proposed"] and len(result.verified) == 1
        )
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "snapshot_id": snapshot.snapshot_id,
        "source_revision": archive.revision.revision_id,
        "producer_commit": PRODUCER_COMMIT,
        "verified_observations": len(result.verified),
        "statement_states": sorted(row.state for row in result.statements.record.statements),
        "input_digests": {row.path: row.sha256 for row in archive.revision.artifacts},
        "refused_rows": [asdict(row) for row in result.refusals],
        "profile_diagnostics": [
            row.model_dump(mode="json") for row in result.statements.diagnostics
        ],
    }
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def _intact(archive: Archive, copied: Archive, store: LocalSnapshotPublisher) -> bool:
    return archive.source == copied.source and all(
        store.artifact(archive.revision, row.path) == row.data for row in archive.source.artifacts
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new or empty output folder")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--archive", type=Path, help="producer archive with a raw clip.mp4")
    inputs.add_argument("--fixture", type=Path, help="synthetic fixture with an ASCII-encoded clip")
    args = parser.parse_args()
    try:
        result = run(args.out, args.fixture or args.archive, fixture=args.fixture is not None)
    except (ValueError, OSError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / "report.json")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
