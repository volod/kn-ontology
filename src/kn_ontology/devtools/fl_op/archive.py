"""Load immutable native fl-op artifacts from a pinned, read-only archive."""

import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Final, Literal

from pydantic import ConfigDict, Field

from kn_ontology.anchors.resolve import AnchorFailure, AnchorTarget
from kn_ontology.anchors.selectors import RecordTable
from kn_ontology.contracts.base import JsonObject, StrictRow
from kn_ontology.contracts.snapshot import ARTIFACT_PATH_PATTERN, SourceRevision
from kn_ontology.contracts.statements import TimeInterval, instant
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.keys import version_digest
from kn_ontology.snapshot.build import SourceArtifact, SourceInput, source_revision

PRODUCER_COMMIT = "1f452ecaeded92c6bbbd4a86de9ded1ea7444e60"
COLLECTION = "fl-op:planning"
BINDING = "archive.json"
PLAN: Final = "plan.json"
SNAPSHOT: Final = "snapshot.json"
ARCHIVE_SCHEMA = "kn-ontology.fl-op-archive.v1"
SCENARIO_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
_HASH_EXCLUSIONS = {"schema_version", "snapshot_hash", "snapshot_id", "generated_at"}


class FilePin(StrictRow):
    path: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)


class Pair(StrictRow):
    snapshot: FilePin
    plan: FilePin
    observation_id: str | None = None


class Binding(StrictRow):
    schema_version: Literal["kn-ontology.fl-op-archive.v1"]
    producer_commit: str = Field(pattern=rf"^{PRODUCER_COMMIT}$")
    scenario_id: str = Field(pattern=SCENARIO_PATTERN)
    task_id: str = Field(min_length=1)
    revisions: tuple[Pair, ...] = Field(min_length=1)


class _ProducerRow(StrictRow):
    """Only fields used by the pilot. The archive retains the full native records."""

    model_config = ConfigDict(extra="ignore")


class Task(_ProducerRow):
    task_id: str
    order_id: str
    location_ref: str
    work_quantity: int | float | None = None
    work_quantity_unit: str = ""


class Asset(_ProducerRow):
    asset_id: str
    status: str
    name: str
    valid_from: str | None = None
    valid_to: str | None = None


class Observation(_ProducerRow):
    observation_id: str
    entity_ref: str
    metric: str
    value: int | float | None = None
    unit: str | None = None
    observed_at: str | None = None
    ingested_at: str | None = None


class Snapshot(_ProducerRow):
    schema_version: Literal["1.0"]
    snapshot_id: str
    snapshot_hash: str = Field(pattern=SHA256_PATTERN)
    effective_at: str
    planning_mode: Literal["periodic", "rolling"]
    tasks: list[Task]
    assets: list[Asset]
    observations: list[Observation]


class Assignment(_ProducerRow):
    assignment_id: str
    task_id: str
    asset_ids: list[str]
    operator_ids: list[str]
    planned_start: str
    planned_finish: str


class Action(_ProducerRow):
    action: str
    task_id: str
    evidence: JsonObject


class Plan(_ProducerRow):
    schema_version: Literal["1.0"]
    plan_id: str
    origin_plan_id: str
    revision_id: str
    parent_revision_id: str | None = None
    planning_mode: Literal["periodic", "rolling"]
    snapshot_id: str
    snapshot_hash: str = Field(pattern=SHA256_PATTERN)
    generated_at: str
    effective_from: str
    effective_to: str | None = None
    assignments: list[Assignment]
    corrective_actions: list[Action]


@dataclass(frozen=True, slots=True)
class Revision:
    pair: Pair
    snapshot: Snapshot
    plan: Plan
    source: SourceInput
    revision: SourceRevision


@dataclass(frozen=True, slots=True)
class Archive:
    binding: Binding
    declaration: bytes
    revisions: tuple[Revision, ...]


def _read(root: Path, name: str) -> bytes:
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{name} escapes the producer archive")
    return path.read_bytes()


def _native_snapshot_hash(raw: JsonObject) -> str:
    content = {key: value for key, value in raw.items() if key not in _HASH_EXCLUSIONS}
    if "quality_findings" in content:
        content["quality_findings"] = [
            {key: value for key, value in row.items() if key != "detected_at"}
            for row in content["quality_findings"]
        ]
    return version_digest({"namespace": "snapshot", "namespace_version": "1", "payload": content})


def _revision(root: Path, binding: Binding, pair: Pair) -> Revision:
    artifacts = (
        SourceArtifact(SNAPSHOT, _read(root, pair.snapshot.path), pair.snapshot.sha256),
        SourceArtifact(PLAN, _read(root, pair.plan.path), pair.plan.sha256),
    )
    source = SourceInput(f"fl-op:{binding.scenario_id}", artifacts)
    revision = source_revision(source)
    raw = json.loads(artifacts[0].data)
    snapshot = Snapshot.model_validate(raw)
    if snapshot.snapshot_hash != _native_snapshot_hash(raw):
        raise ValueError(f"{pair.snapshot.path}: native canonical snapshot hash differs")
    plan = Plan.model_validate_json(artifacts[1].data)
    if (plan.snapshot_id, plan.snapshot_hash, plan.planning_mode) != (
        snapshot.snapshot_id,
        snapshot.snapshot_hash,
        snapshot.planning_mode,
    ):
        raise ValueError(f"{pair.plan.path}: plan does not cite the supplied canonical snapshot")
    instant(snapshot.effective_at)
    instant(plan.generated_at)
    TimeInterval(start=plan.effective_from, end=plan.effective_to)
    return Revision(pair, snapshot, plan, source, revision)


def read_archive(root: Path) -> Archive:
    root = root.resolve()
    declaration = _read(root, BINDING)
    binding = Binding.model_validate_json(declaration)
    revisions = tuple(_revision(root, binding, pair) for pair in binding.revisions)
    plans = [row.plan for row in revisions]
    if len({row.revision_id for row in plans}) != len(plans):
        raise ValueError("archive repeats the same plan revision ID")
    for before, after in pairwise(plans):
        if (after.parent_revision_id, after.origin_plan_id) != (
            before.revision_id,
            before.origin_plan_id,
        ):
            raise ValueError("archive plan revisions do not form one parent chain")
        if instant(after.effective_from) < instant(before.effective_from):
            raise ValueError("archive plan revision goes backward in valid time")
    return Archive(binding, declaration, revisions)


_TABLES = {
    SNAPSHOT: {"tasks": "task", "assets": "asset", "observations": "observation"},
    PLAN: {"assignments": "assignment"},
}


def native_records(target: AnchorTarget) -> RecordTable:
    """Index embedded rows by native IDs. Fields keep the original serialized values."""
    artifact = target.reference.artifact
    if artifact not in _TABLES:
        return {}
    raw = json.loads(target.data)
    rows: dict[str, JsonObject] = {}

    def add(key: str, row: JsonObject) -> None:
        if key in rows:
            raise AnchorFailure("ambiguous-key", f"{artifact} has duplicate record {key}")
        rows[key] = row

    for field, prefix in _TABLES[artifact].items():
        for row in raw[field]:
            add(f"{prefix}/{row[f'{prefix}_id']}", row)
    if artifact == PLAN:
        add(f"plan/{raw['revision_id']}", raw)
        for row in raw["corrective_actions"]:
            add(f"action/{row['task_id']}/{row['action']}", row)
    return rows
