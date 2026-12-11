"""Read the pinned subset of ss-video's offline analysis4d artifacts."""

import base64
import json
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Final, Literal

from pydantic import ConfigDict, Field, JsonValue

from kn_ontology.anchors.resolve import AnchorTarget
from kn_ontology.anchors.selectors import RecordTable
from kn_ontology.contracts.anchors import Timebase
from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.snapshot import ARTIFACT_PATH_PATTERN, LOGICAL_ID_PATTERN, SourceRevision
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.snapshot.build import SourceArtifact, SourceInput, source_revision

PRODUCER_COMMIT = "703e3c943dbc960a16cbc859680172c5a7ba5255"
COLLECTION = "ss-video:observations"
BINDING = "media-binding.json"
CLIP = "clip.mp4"
MANIFEST = "manifest.json"
TIMELINE: Final = "timeline.json"
PROPOSALS: Final = "proposals.jsonl"
TRACKS = "tracks.jsonl"
DELTAS = "graph-deltas.jsonl"
QA = "qa.jsonl"
_REQUIRED = {
    TIMELINE: ("timeline", "ss-video.scene-timeline.v1"),
    PROPOSALS: ("proposals", "ss-video.proposal.v1"),
    TRACKS: ("tracks", "ss-video.track.v1"),
    DELTAS: ("graph_deltas", "ss-video.graph-delta.v1"),
    QA: ("qa", "ss-video.qa.v1"),
}

type Seconds = Decimal | int
type Status = Literal["accepted", "rejected", "uncertain", "corrected"]
type Record = dict[str, JsonValue]


class Binding(StrictRow):
    """Producer-supplied association between one postflight archive and its zero-origin clip."""

    schema_version: Literal["kn-ontology.ss-video-media-binding.v1"]
    producer_commit: str = Field(pattern=rf"^{PRODUCER_COMMIT}$")
    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    mission_id: str
    manifest_sha256: str = Field(pattern=SHA256_PATTERN)
    clip_sha256: str = Field(pattern=SHA256_PATTERN)
    stream: str = Field(min_length=1)
    start_pts: Literal[0]
    timebase: Timebase | None = None
    duration: int = Field(gt=0)


class _NativeRow(StrictRow):
    """A projection of the pinned upstream model. Preserve all original bytes separately."""

    model_config = ConfigDict(extra="ignore")


class _MissionRow(_NativeRow):
    mission_id: str


class Frame(_NativeRow):
    name: str
    metric_scale: Literal["metric", "relative", "unavailable"]
    calibration_id: str | None = None


class Entry(_NativeRow):
    path: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    kind: str
    schema_version: str
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    bytes: int = Field(ge=0)


class Stage(_NativeRow):
    stage: str


class Manifest(_MissionRow):
    schema_version: Literal["ss-video.analysis4d-manifest.v1"]
    profile: Literal["fast", "deep"]
    created_at: str
    coordinate_frame: Frame
    artifacts: list[Entry]
    stages: list[Stage]


class Verification(_NativeRow):
    status: Status
    rules: list[str] = Field(default_factory=list)


class FrameEvidence(_NativeRow):
    track_ids: list[str]
    mask_ref: str | None = None
    geometry_ref: str | None = None


class Event(_NativeRow):
    event_id: str
    type: str
    start_sec: Seconds
    end_sec: Seconds
    participants: list[str]
    verification: Verification
    evidence: list[FrameEvidence] = Field(default_factory=list)
    supersedes: str | None = None


class Timeline(_MissionRow):
    schema_version: Literal["ss-video.scene-timeline.v1"]
    profile: Literal["fast", "deep"]
    coordinate_frame: Frame
    model_manifest_ref: Literal["manifest.json"]
    events: list[Event] = Field(default_factory=list)


class Proposal(_MissionRow):
    schema_version: Literal["ss-video.proposal.v1"]
    proposal_id: str
    claim_kind: Literal["relation", "action", "attribute", "event"]
    text: str
    subject_id: str | None = None
    predicate: str | None = None
    start_sec: Seconds | None = None
    end_sec: Seconds | None = None
    verification_status: Status
    supersedes: str | None = None


class Track(_MissionRow):
    schema_version: Literal["ss-video.track.v1"]
    track_id: str
    label_normalized: str


class Node(_NativeRow):
    node_id: str
    kind: Literal["track", "agent", "region", "place"]
    label: str
    track_id: str | None = None


class Delta(_MissionRow):
    schema_version: Literal["ss-video.graph-delta.v1"]
    node: Node | None = None


@dataclass(frozen=True, slots=True)
class Archive:
    source: SourceInput
    revision: SourceRevision
    binding: Binding
    manifest: Manifest
    timeline: Timeline
    proposals: tuple[Proposal, ...]
    tracks: dict[str, str]
    nodes: dict[str, Node]


def _read(root: Path, relative: str) -> bytes:
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{relative} escapes the archive directory")
    return path.read_bytes()


def _clip(root: Path, encoded: bool) -> bytes:
    if encoded:
        return base64.b64decode(b"".join(_read(root, CLIP + ".base64").split()), validate=True)
    return _read(root, CLIP)


def _artifact_rows(root: Path, manifest: Manifest) -> dict[str, SourceArtifact]:
    rows: dict[str, SourceArtifact] = {}
    declarations = {row.path: (row.kind, row.schema_version) for row in manifest.artifacts}
    if (
        len(declarations) != len(manifest.artifacts)
        or not _REQUIRED.items() <= declarations.items()
    ):
        raise ValueError("manifest artifact declarations differ from the pinned producer format")
    if {BINDING, CLIP, MANIFEST} & declarations.keys():
        raise ValueError("manifest repeats an archive binding artifact")
    for row in manifest.artifacts:
        data = _read(root, row.path)
        if len(data) != row.bytes:
            raise ValueError(f"{row.path}: bytes differ from the producer manifest")
        rows[row.path] = SourceArtifact(row.path, data, row.sha256.removeprefix("sha256:"))
    return rows


def _read_lines[T: _NativeRow](artifact: SourceArtifact, model: type[T]) -> tuple[T, ...]:
    return tuple(
        model.model_validate(json.loads(line, parse_float=Decimal))
        for line in artifact.data.splitlines()
        if line.strip()
    )


def read_archive(root: Path, *, encoded_clip: bool = False) -> Archive:
    root = root.resolve()
    declaration = _read(root, BINDING)
    binding = Binding.model_validate_json(declaration)
    producer_manifest = _read(root, MANIFEST)
    if sha256(producer_manifest).hexdigest() != binding.manifest_sha256:
        raise ValueError("manifest digest differs from the media binding")
    manifest = Manifest.model_validate_json(producer_manifest)
    if not any(row.stage == "strict_verifier" for row in manifest.stages):
        raise ValueError("archive manifest has no strict_verifier stage")
    rows = _artifact_rows(root, manifest)
    source = SourceInput(
        binding.source_id,
        (
            *rows.values(),
            SourceArtifact(MANIFEST, producer_manifest, binding.manifest_sha256),
            SourceArtifact(CLIP, _clip(root, encoded_clip), binding.clip_sha256),
            SourceArtifact(BINDING, declaration),
        ),
    )
    return _parse(source, binding, manifest, rows)


def _parse(
    source: SourceInput, binding: Binding, manifest: Manifest, rows: dict[str, SourceArtifact]
) -> Archive:
    revision = source_revision(source)
    timeline = Timeline.model_validate(json.loads(rows[TIMELINE].data, parse_float=Decimal))
    if (timeline.profile, timeline.coordinate_frame) != (
        manifest.profile,
        manifest.coordinate_frame,
    ):
        raise ValueError("timeline profile or frame differs from the manifest")
    proposals = _read_lines(rows[PROPOSALS], Proposal)
    tracks = _read_lines(rows[TRACKS], Track)
    deltas = _read_lines(rows[DELTAS], Delta)
    missions = {row.mission_id for row in (*proposals, *tracks, *deltas, manifest, timeline)}
    if missions != {binding.mission_id}:
        raise ValueError("archive mixes producer mission IDs")
    return Archive(
        source,
        revision,
        binding,
        manifest,
        timeline,
        proposals,
        {row.track_id: row.label_normalized for row in tracks},
        {row.node.node_id: row.node for row in deltas if row.node is not None},
    )


def native_records(target: AnchorTarget) -> RecordTable:
    """Expose the unmodified producer row behind a projected statement."""
    path = target.reference.artifact
    if path == TIMELINE:
        records: list[Record] = json.loads(target.data)["events"]
        key = "event_id"
    elif path == PROPOSALS:
        records = [json.loads(line) for line in target.data.splitlines() if line.strip()]
        key = "proposal_id"
    else:
        return {}
    return {str(row[key]): row for row in records}
