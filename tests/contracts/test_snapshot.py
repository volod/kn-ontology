"""The snapshot manifest is an opt-in family whose schema accepts what the builder publishes."""

import json
from typing import Any

import pytest
from jsonschema.validators import validator_for
from pydantic import ValidationError

from kn_ontology.contracts.catalog import (
    EXTENSION_FAMILIES,
    FAMILIES,
    json_schema,
    published_families,
    schema_exports,
)
from kn_ontology.contracts.snapshot import (
    SOURCE_SNAPSHOT_SCHEMA_ID,
    ProvenanceEntry,
    SnapshotChange,
    SourceSnapshot,
    snapshot_id,
)
from kn_ontology.snapshot.build import build_snapshot, snapshot_bytes
from kn_ontology.testing.snapshots import PLANTED_COLLECTION, planted_snapshot_inputs
from tests.keys.fixtures import example

REVISION = example("rev")


def _manifest() -> dict[str, Any]:
    first = build_snapshot(PLANTED_COLLECTION, planted_snapshot_inputs())
    primary, _ = planted_snapshot_inputs(revised=True)
    second = build_snapshot(PLANTED_COLLECTION, [primary], base=first, completeness="partial")
    loaded: dict[str, Any] = json.loads(snapshot_bytes(second))
    return loaded


def _resealed(manifest: dict[str, Any]) -> dict[str, Any]:
    return {**manifest, "snapshot_id": snapshot_id(manifest)}


def test_the_manifest_is_an_opt_in_extension_family() -> None:
    family = EXTENSION_FAMILIES[0]
    assert family.schema_id == SOURCE_SNAPSHOT_SCHEMA_ID and family not in FAMILIES
    assert published_families() == (*FAMILIES, *EXTENSION_FAMILIES)
    path = f"{SOURCE_SNAPSHOT_SCHEMA_ID}/{family.version}.schema.json"
    assert path not in schema_exports() and path in schema_exports(published_families())


def test_the_exported_schema_accepts_a_published_manifest() -> None:
    schema = json_schema(EXTENSION_FAMILIES[0])
    validator_for(schema)(schema).validate(_manifest())


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda row: row["sources"][1].update(refreshed=True), "misdescribe"),
        (lambda row: row["changes"].pop(), "misdescribe"),
        (lambda row: row["sources"].reverse(), "sorted order"),
        (lambda row: row["sources"][0].update(citation="moved"), None),
        (lambda row: row["sources"][0]["artifacts"][0].update(size=1), "content digest"),
        (lambda row: row.update(completeness="complete"), "complete snapshot"),
        (lambda row: row.update(base=None), "first snapshot"),
    ],
)
def test_inconsistent_manifests_are_refused(edit: Any, message: str | None) -> None:
    """A consistent edit fails only on the ID; any other reports its own problem first."""
    manifest = _manifest()
    edit(manifest)
    with pytest.raises(ValidationError, match=message or "snapshot ID does not match"):
        SourceSnapshot.model_validate(manifest)
    if message is None:
        assert SourceSnapshot.model_validate(_resealed(manifest)).sources[0].citation == "moved"
        return
    with pytest.raises(ValidationError, match=message):
        SourceSnapshot.model_validate(_resealed(manifest))


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "added", "revision_id": None},
        {"kind": "revised", "previous_revision_id": REVISION},
        {"kind": "metadata", "previous_revision_id": None},
        {"kind": "withdrawn"},
    ],
)
def test_a_change_must_name_the_revisions_its_kind_needs(fields: dict[str, Any]) -> None:
    payload = {"source_id": "planted:a", "revision_id": REVISION, **fields}
    with pytest.raises(ValidationError, match="names the wrong revisions"):
        SnapshotChange.model_validate(payload)


def test_provenance_needs_a_version_or_a_digest() -> None:
    with pytest.raises(ValidationError, match="version or a digest"):
        ProvenanceEntry(kind="extractor", name="markdown")


def _retiring_manifest() -> dict[str, Any]:
    """Both planted sources, then a complete build that retires the secondary one."""
    first = build_snapshot(PLANTED_COLLECTION, planted_snapshot_inputs())
    primary, _ = planted_snapshot_inputs()
    retiring = build_snapshot(PLANTED_COLLECTION, [primary], base=first)
    loaded: dict[str, Any] = json.loads(snapshot_bytes(retiring))
    return loaded


def _as_first_snapshot(row: dict[str, Any]) -> None:
    (source,) = row["sources"]
    row.update(base=None)
    row["changes"] = [
        {
            "source_id": source["source_id"],
            "kind": "added",
            "revision_id": source["revision_id"],
            "previous_revision_id": None,
        }
    ]


def _also_in_view(row: dict[str, Any]) -> None:
    fields = {key: value for key, value in row["retired"][0].items() if key != "reason"}
    row["sources"].append({**fields, "refreshed": True})


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda row: row["sources"][0]["artifacts"].reverse(), "unique paths"),
        (lambda row: row["sources"][0].update(source_id="planted:other"), "revision ID"),
        (_also_in_view, "both in view and retired"),
        (lambda row: row["retired"][0].update(reason="withdrawn"), "misdescribe"),
        (_as_first_snapshot, "no retired sources"),
    ],
)
def test_inconsistent_retirements_and_revisions_are_refused(edit: Any, message: str) -> None:
    manifest = _retiring_manifest()
    edit(manifest)
    with pytest.raises(ValidationError, match=message):
        SourceSnapshot.model_validate(_resealed(manifest))
