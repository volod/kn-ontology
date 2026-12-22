#!/usr/bin/env python3
"""Verify the fl-op JSON exchange with the Python 3.10 standard library."""

import argparse
import json
import platform
from hashlib import sha256
from pathlib import Path
from typing import Any

JsonObject = dict[str, Any]

_NATIVE_TABLES = (
    ("assignments", "assignment"),
    ("assets", "asset"),
    ("tasks", "task"),
    ("observations", "observation"),
)


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(payload: object) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def content_key(code: int, label: str, fields: JsonObject) -> str:
    """A kn-key/v1 layout P content key, rebuilt from the identifier specification alone."""
    identity = sha256(
        json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).digest()
    hashed = sha256(b"kn-key/v1\0" + code.to_bytes(2, "big") + identity).digest()
    bits = int.from_bytes(hashed, "big") >> (256 - 110)
    value = (
        (code << 116)
        | ((bits >> 74) << 80)
        | (8 << 76)
        | (((bits >> 62) & 0xFFF) << 64)
        | (2 << 62)
        | (bits & ((1 << 62) - 1))
    )
    return f"{label}-{value:032x}"


def reference_key(ref: JsonObject) -> str:
    """Recipe `ref` (kind 12) of a record selector: source, revision, artifact, selector."""
    selector = {"key": ref["selector"]["key"]}
    if ref["selector"].get("field") is not None:
        selector["field"] = ref["selector"]["field"]
    fields = {
        "source_id": ref["source_id"],
        "revision": ref["revision_id"],
        "artifact": ref["artifact"],
        "artifact_sha256": ref["artifact_sha256"],
        "selector": {"type": "record", "value": selector},
    }
    return content_key(12, "ref", fields)


def read_pin(root: Path, pin: JsonObject) -> tuple[bytes, JsonObject]:
    path = (root / pin["path"]).resolve()
    require(path.is_relative_to(root), "producer path escapes the archive")
    data = path.read_bytes()
    require(sha256(data).hexdigest() == pin["sha256"], f"producer digest differs for {pin['path']}")
    return data, json.loads(data)


def native_records(payload: JsonObject) -> dict[str, JsonObject]:
    rows = {}
    for field, prefix in _NATIVE_TABLES:
        for row in payload.get(field, []):
            key = f"{prefix}/{row[f'{prefix}_id']}"
            require(key not in rows, f"ambiguous native record {key}")
            rows[key] = row
    for row in payload.get("corrective_actions", []):
        key = f"action/{row['task_id']}/{row['action']}"
        require(key not in rows, f"ambiguous native record {key}")
        rows[key] = row
    return rows


def source_revision(revision: JsonObject, files: dict[str, tuple[bytes, JsonObject]]) -> str:
    content = digest(
        [[path, sha256(data).hexdigest(), len(data)] for path, (data, _) in sorted(files.items())]
    )
    return content_key(10, "rev", {"source_id": revision["source_id"], "content": content})


def check_anchors(
    revision: JsonObject, files: dict[str, tuple[bytes, JsonObject]]
) -> dict[str, JsonObject]:
    tables = {path: native_records(payload) for path, (_, payload) in files.items()}
    anchors = {}
    for row in revision["evidence"]:
        ref, selected = row["reference"], row["evidence"]
        path, selector = ref["artifact"], ref["selector"]
        identity = reference_key(ref)
        require(identity == row["reference_id"] and identity not in anchors, "anchor ID differs")
        require(ref["source_id"] == revision["source_id"], "reference crosses scenarios")
        require(ref["revision_id"] == revision["source_revision_id"], "reference crosses revisions")
        require(
            ref["artifact_sha256"] == sha256(files[path][0]).hexdigest(), "reference digest differs"
        )
        require(selector["kind"] == selected["kind"] == "record", "expected structured evidence")
        key, field = selector["key"], selector["field"]
        require((key, field) == (selected["key"], selected["field"]), "evidence selector differs")
        require(
            digest(tables[path][key][field]) == digest(selected["value"]),
            "evidence field value differs",
        )
        anchors[identity] = ref
    return anchors


def _value(fields: dict[tuple[str, str, str], Any], path: str, prefix: str, field: str) -> Any:
    matches = [
        value
        for (artifact, key, name), value in fields.items()
        if artifact == path and key.startswith(prefix) and name == field
    ]
    require(len(matches) == 1, f"expected one field {path}/{prefix}/{field}")
    return matches[0]


def _assignment(
    claim: JsonObject, subject: str, member: str, fields: dict[tuple[str, str, str], Any]
) -> None:
    resources = [
        value
        for (path, key, field), value in fields.items()
        if path == "plan.json"
        and key.startswith("assignment/")
        and field in {"asset_ids", "operator_ids"}
    ]
    require(len(resources) == 1 and member in resources[0], "resource is not assigned")
    require(
        _value(fields, "snapshot.json", f"asset/{member}", "asset_id") == member, "asset ID differs"
    )
    _planned_window(claim, subject, fields)


def _planned_window(
    claim: JsonObject, subject: str, fields: dict[tuple[str, str, str], Any]
) -> None:
    require(
        _value(fields, "plan.json", "assignment/", "task_id") == subject, "assignment task differs"
    )
    interval = {
        edge: _value(fields, "plan.json", "assignment/", field)
        for edge, field in (("start", "planned_start"), ("end", "planned_finish"))
    }
    require(claim["effective"] == interval, "assignment interval differs")


def _volume(
    claim: JsonObject,
    subject: str,
    qualifiers: dict[str, str],
    fields: dict[tuple[str, str, str], Any],
) -> None:
    if qualifiers["status"] == "planned":
        _planned_window(claim, subject, fields)
        key, value_field, unit_field = f"task/{subject}", "work_quantity", "work_quantity_unit"
    else:
        require(
            qualifiers["status"] == "observed" and claim["effective"] is None,
            "observation basis differs",
        )
        key, value_field, unit_field = "observation/", "value", "unit"
        require(
            qualifiers["observed-at"] == _value(fields, "snapshot.json", key, "observed_at"),
            "measurement time differs",
        )
        require(
            claim["recorded_at"] == _value(fields, "snapshot.json", key, "ingested_at"),
            "ingestion time differs",
        )
        require(
            _value(fields, "snapshot.json", key, "entity_ref")
            == _value(fields, "snapshot.json", f"task/{subject}", "location_ref"),
            "measurement work site differs",
        )
        require(
            _value(fields, "snapshot.json", key, "metric") == claim["property"], "metric differs"
        )
    value = _value(fields, "snapshot.json", key, value_field)
    unit = _value(fields, "snapshot.json", key, unit_field)
    require(type(value) in (int, float) and unit == "m3", "expected typed volume in m3")
    require(claim["value"] == {"kind": "literal", "value": value, "unit": unit}, "volume differs")


def _condition(claim: JsonObject, subject: str, fields: dict[tuple[str, str, str], Any]) -> None:
    prefix = f"asset/{subject}"
    value = _value(fields, "snapshot.json", prefix, "status")
    require(
        claim["value"] == {"kind": "literal", "value": value, "unit": None},
        "asset condition differs",
    )
    start = fields.get(("snapshot.json", prefix, "valid_from"))
    end = fields.get(("snapshot.json", prefix, "valid_to"))
    require(
        claim["effective"] == ({"start": start, "end": end} if start or end else None),
        "asset validity differs",
    )


def check_claims(
    revision: JsonObject,
    scenario: str,
    profile: JsonObject,
    anchors: dict[str, JsonObject],
    files: dict[str, tuple[bytes, JsonObject]],
) -> None:
    objects = {}
    for row in revision["objects"]:
        key = digest([scenario, row["kind"], row["native_id"]])
        require(row["object_id"] == f"fl-op:{row['kind']}/{key}", "object scenario key differs")
        objects[row["object_id"]] = row["native_id"]
    tables = {path: native_records(payload) for path, (_, payload) in files.items()}
    for claim in revision["statements"]:
        require(claim["profile"] == profile, "statement profile differs")
        qualifiers = {row["name"]: row["value"] for row in claim["qualifiers"]}
        require(qualifiers["scenario"] == scenario, "statement crosses scenarios")
        require(
            qualifiers["plan-revision"] == revision["plan_revision_id"], "statement crosses plans"
        )
        fields = {}
        for ref in claim["evidence"]:
            require(anchors[reference_key(ref)] == ref, "statement has unresolved reference")
            path, selector = ref["artifact"], ref["selector"]
            key, field = selector["key"], selector["field"]
            fields[path, key, field] = tables[path][key][field]
        _check_claim(claim, objects, qualifiers, fields)


def _check_claim(
    claim: JsonObject,
    objects: dict[str, str],
    qualifiers: dict[str, str],
    fields: dict[tuple[str, str, str], Any],
) -> None:
    prop, subject = claim["property"], objects[claim["subject"]]
    if prop == "assigned-resource":
        require(qualifiers["status"] == "planned", "assignment basis differs")
        _assignment(claim, subject, objects[claim["value"]["object_id"]], fields)
    elif prop == "earthwork-volume":
        _volume(claim, subject, qualifiers, fields)
    elif prop == "resource-status":
        require(qualifiers["status"] == "recorded", "condition basis differs")
        _condition(claim, subject, fields)
    elif prop == "corrective-action":
        require(qualifiers["status"] == "recorded", "corrective action basis differs")
        key = f"action/{subject}/{claim['value']['value']}"
        require(fields["plan.json", key, "action"] == claim["value"]["value"], "action differs")
    else:
        raise ValueError(f"unsupported projected property {prop}")


def _check_revision_header(revision: JsonObject, plan: JsonObject, snapshot: JsonObject) -> None:
    require(
        revision["effective"] == {"start": plan["effective_from"], "end": plan["effective_to"]},
        "plan validity differs",
    )
    require(revision["generated_at"] == plan["generated_at"], "plan recorded time differs")
    for key in ("plan_id", "origin_plan_id", "parent_revision_id"):
        require(revision[key] == plan[key], f"{key} differs")
    require(revision["plan_revision_id"] == plan["revision_id"], "plan revision differs")
    for key in ("snapshot_id", "snapshot_hash"):
        require(revision[f"producer_{key}"] == plan[key] == snapshot[key], f"{key} differs")


def verify(run_dir: Path) -> JsonObject:
    view = json.loads((run_dir / "explanation.json").read_bytes())
    require(
        view["schema_version"] == "kn-ontology.fl-op-plan-explanation.v1",
        "unsupported exchange version",
    )
    root = (run_dir / "archive").resolve()
    binding = json.loads((root / "archive.json").read_bytes())
    for key in ("scenario_id", "producer_commit", "task_id"):
        require(view[key] == binding[key], f"{key} differs from archive binding")
    evidence_count = 0
    for revision, pair in zip(view["revisions"], binding["revisions"], strict=True):
        require(
            revision["archive"] == {**pair, "observation_id": pair.get("observation_id")},
            "producer paths or pins differ from binding",
        )
        files = {f"{key}.json": read_pin(root, pair[key]) for key in ("snapshot", "plan")}
        plan, snapshot = files["plan.json"][1], files["snapshot.json"][1]
        _check_revision_header(revision, plan, snapshot)
        require(revision["source_id"] == f"fl-op:{view['scenario_id']}", "source scenario differs")
        require(
            revision["source_revision_id"] == source_revision(revision, files),
            "source revision differs",
        )
        anchors = check_anchors(revision, files)
        check_claims(revision, view["scenario_id"], view["profile"], anchors, files)
        evidence_count += len(anchors)
    return {
        "passed": True,
        "python": platform.python_version(),
        "scenario_id": view["scenario_id"],
        "plan_revisions": [revision["plan_revision_id"] for revision in view["revisions"]],
        "checked_evidence_fields": evidence_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.run_dir)
    args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
