import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema.validators import validator_for
from pydantic import ValidationError

from kn_ontology.contracts.catalog import EXTENSION_FAMILIES, json_schema, schema_exports
from kn_ontology.contracts.passages import PASSAGE_CATALOG_SCHEMA_ID, PassageCatalog
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.passages import planted_passages
from kn_ontology.testing.snapshots import PLANTED_COLLECTION
from tests.keys.fixtures import example


@pytest.fixture
def catalog(tmp_path: Path) -> PassageCatalog:
    fixture = planted_passages()
    store = LocalSnapshotPublisher(tmp_path)
    snapshot = store.publish(PLANTED_COLLECTION, fixture.documents)
    return build_passage_catalog(snapshot, store, fixture.scope(snapshot), completeness="complete")


def test_catalog_schema_is_opt_in_and_validates_the_round_trip(catalog: PassageCatalog) -> None:
    family = next(row for row in EXTENSION_FAMILIES if row.schema_id == PASSAGE_CATALOG_SCHEMA_ID)
    assert f"{PASSAGE_CATALOG_SCHEMA_ID}/{family.version}.schema.json" not in schema_exports()
    schema = json_schema(family)
    payload = catalog_bytes(catalog)
    validator_for(schema)(schema).validate(json.loads(payload))
    assert catalog_bytes(PassageCatalog.model_validate_json(payload)) == payload


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"text": "short"}, "length differs"),
        ({"key": "replacement"}, "passage ID differs"),
        ({"passage_revision_id": example("prev")}, "revision ID differs"),
    ],
)
def test_inconsistent_passages_are_refused(
    catalog: PassageCatalog, updates: dict[str, Any], message: str
) -> None:
    payload = json.loads(catalog_bytes(catalog))
    payload["partitions"][0]["passages"][0].update(updates)
    with pytest.raises(ValidationError, match=message):
        PassageCatalog.model_validate_json(json.dumps(payload))


def test_a_catalog_refuses_duplicate_partitions(catalog: PassageCatalog) -> None:
    payload = json.loads(catalog_bytes(catalog))
    payload["partitions"].insert(0, payload["partitions"][0])
    with pytest.raises(ValidationError, match="distinct source IDs"):
        PassageCatalog.model_validate_json(json.dumps(payload))


def test_passages_lists_every_partition_in_source_order(catalog: PassageCatalog) -> None:
    rows = catalog.passages()
    assert [row.passage_id for row in rows] == [
        row.passage_id for part in catalog.partitions for row in part.passages
    ]
    assert len({row.reference.source_id for row in rows}) == len(catalog.partitions) > 1
