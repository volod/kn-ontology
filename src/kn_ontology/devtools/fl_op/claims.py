"""Map archived assignments, corrective actions, and a volume comparison to typed claims."""

from dataclasses import dataclass
from typing import Literal

from kn_ontology.contracts.statements import LiteralValue, TimeInterval, instant
from kn_ontology.devtools.fl_op.archive import PLAN, SNAPSHOT, Asset, Assignment, Revision, Task

VOLUME_METRIC = "earthwork-volume"
ASSET_LOSS = "reassigned-after-asset-loss"

type Status = Literal["planned", "observed", "recorded"]
type TablePath = Literal["plan.json", "snapshot.json"]


@dataclass(frozen=True, slots=True)
class FieldPin:
    artifact: TablePath
    key: str
    field: str


@dataclass(frozen=True, slots=True)
class Entity:
    kind: Literal["task", "asset"]
    native_id: str
    label: str


@dataclass(frozen=True, slots=True)
class Claim:
    subject: Entity
    property: str
    value: Entity | LiteralValue
    status: Status
    evidence: tuple[FieldPin, ...]
    effective: TimeInterval | None = None
    observed_at: str | None = None
    recorded_at: str | None = None


@dataclass(frozen=True, slots=True)
class InputFinding:
    code: str
    record: str
    detail: str


def _asset(raw_id: str, assets: dict[str, Asset]) -> Entity:
    asset = assets.get(raw_id)
    return Entity("asset", raw_id, (asset.name if asset else "") or raw_id)


def _condition(asset: Asset, entity: Entity, why: FieldPin) -> Claim:
    effective = None
    if asset.valid_from is not None or asset.valid_to is not None:
        effective = TimeInterval(start=asset.valid_from, end=asset.valid_to)
    key = f"asset/{asset.asset_id}"
    evidence: tuple[FieldPin, ...] = (why, FieldPin(SNAPSHOT, key, "status"))
    if effective:
        evidence += (FieldPin(SNAPSHOT, key, "valid_from"), FieldPin(SNAPSHOT, key, "valid_to"))
    return Claim(
        entity,
        "resource-status",
        LiteralValue(kind="literal", value=asset.status),
        "recorded",
        evidence,
        effective=effective,
    )


def _assigned(
    task: Task, row: Assignment, assets: dict[str, Asset], effective: TimeInterval
) -> list[Claim]:
    subject = Entity("task", task.task_id, task.order_id)
    key = f"assignment/{row.assignment_id}"
    window = (FieldPin(PLAN, key, "planned_start"), FieldPin(PLAN, key, "planned_finish"))
    claims = []
    for field, resource_ids in (("asset_ids", row.asset_ids), ("operator_ids", row.operator_ids)):
        membership = FieldPin(PLAN, key, field)
        for raw_id in resource_ids:
            resource = _asset(raw_id, assets)
            claims.append(
                Claim(
                    subject,
                    "assigned-resource",
                    resource,
                    "planned",
                    (
                        membership,
                        *window,
                        FieldPin(PLAN, key, "task_id"),
                        FieldPin(SNAPSHOT, f"asset/{raw_id}", "asset_id"),
                    ),
                    effective=effective,
                )
            )
            if asset := assets.get(raw_id):
                claims.append(_condition(asset, resource, membership))
    if task.work_quantity is not None:
        task_key = f"task/{task.task_id}"
        claims.append(
            Claim(
                subject,
                VOLUME_METRIC,
                LiteralValue(
                    kind="literal", value=task.work_quantity, unit=task.work_quantity_unit or None
                ),
                "planned",
                (
                    *window,
                    FieldPin(PLAN, key, "task_id"),
                    FieldPin(SNAPSHOT, task_key, "work_quantity"),
                    FieldPin(SNAPSHOT, task_key, "work_quantity_unit"),
                ),
                effective=effective,
            )
        )
    return claims


def _corrective(revision: Revision, task: Task, assets: dict[str, Asset]) -> list[Claim]:
    claims = []
    for row in revision.plan.corrective_actions:
        if (row.task_id, row.action) != (task.task_id, ASSET_LOSS):
            continue
        key = f"action/{task.task_id}/{row.action}"
        pin = FieldPin(PLAN, key, "evidence")
        claims.append(
            Claim(
                Entity("task", task.task_id, task.order_id),
                "corrective-action",
                LiteralValue(kind="literal", value=row.action),
                "recorded",
                (pin, FieldPin(PLAN, key, "action"), FieldPin(PLAN, key, "task_id")),
            )
        )
        for asset_id in _lost_assets(row.evidence.get("lost_assets")):
            if asset := assets.get(asset_id):
                claims.append(_condition(asset, _asset(asset_id, assets), pin))
    return claims


def _lost_assets(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError("malformed lost_assets on the saved fl-op corrective action")
    return tuple(value)


def _observation(revision: Revision, task: Task, key: str) -> Claim | InputFinding:
    records = [row for row in revision.snapshot.observations if row.observation_id == key]
    record_key = f"observation/{key}"
    if len(records) != 1:
        code = "ambiguous-key" if records else "unknown-record"
        return InputFinding(code, record_key, "Expected one pinned measurement in the snapshot.")
    row = records[0]
    if (row.metric, row.entity_ref) != (VOLUME_METRIC, task.location_ref):
        return InputFinding(
            "observation-scope", record_key, "Measurement metric or work site differs."
        )
    if row.observed_at is None or row.value is None:
        return InputFinding(
            "incomplete-observation", record_key, "Measurement lacks time or value."
        )
    as_of = instant(revision.snapshot.effective_at)
    if any(instant(stamp) > as_of for stamp in (row.observed_at, row.ingested_at) if stamp):
        return InputFinding(
            "observation-after-snapshot", record_key, "Measurement postdates its snapshot."
        )
    fields = ("value", "unit", "metric", "entity_ref", "observed_at", "ingested_at")
    return Claim(
        Entity("task", task.task_id, task.order_id),
        VOLUME_METRIC,
        LiteralValue(kind="literal", value=row.value, unit=row.unit or None),
        "observed",
        (
            *tuple(FieldPin(SNAPSHOT, record_key, field) for field in fields),
            FieldPin(SNAPSHOT, f"task/{task.task_id}", "location_ref"),
        ),
        observed_at=row.observed_at,
        recorded_at=row.ingested_at,
    )


def claims(revision: Revision, task_id: str) -> tuple[list[Claim], list[InputFinding]]:
    tasks = [row for row in revision.snapshot.tasks if row.task_id == task_id]
    if len(tasks) != 1:
        code = "ambiguous-key" if tasks else "unknown-record"
        return [], [InputFinding(code, f"task/{task_id}", "Expected one task in this snapshot.")]
    task = tasks[0]
    assets = {row.asset_id: row for row in revision.snapshot.assets}
    result: list[Claim] = []
    findings: list[InputFinding] = []
    for row in revision.plan.assignments:
        if row.task_id != task_id:
            continue
        try:
            period = TimeInterval(start=row.planned_start, end=row.planned_finish)
        except ValueError:
            findings.append(
                InputFinding(
                    "invalid-assignment-window",
                    f"assignment/{row.assignment_id}",
                    "Assignment needs an ordered window with offset timestamps.",
                )
            )
            continue
        result.extend(_assigned(task, row, assets, period))
    result.extend(_corrective(revision, task, assets))
    if revision.pair.observation_id:
        measurement = _observation(revision, task, revision.pair.observation_id)
        if isinstance(measurement, InputFinding):
            findings.append(measurement)
        else:
            result.append(measurement)
    return result, findings
