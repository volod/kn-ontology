import json
from pathlib import Path

import pytest
from jsonschema.validators import validator_for
from pydantic import ValidationError

from kn_ontology.contracts.catalog import EXTENSION_FAMILIES, json_schema, schema_exports
from kn_ontology.contracts.knowledge_map import KNOWLEDGE_MAP_SCHEMA_ID, KnowledgeMap
from kn_ontology.maps.project import project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.testing.knowledge_maps import planted_maps
from tests.keys.fixtures import example


def test_map_is_opt_in_and_every_view_matches_its_schema(tmp_path: Path) -> None:
    planted = planted_maps(tmp_path)
    maps = project_knowledge_maps(
        planted.snapshot, planted.catalog, planted.profile, planted.record()
    )
    family = next(row for row in EXTENSION_FAMILIES if row.schema_id == KNOWLEDGE_MAP_SCHEMA_ID)
    assert f"{family.schema_id}/{family.version}.schema.json" not in schema_exports()
    schema = json_schema(family)
    validator = validator_for(schema)(schema)
    for view in (maps.topic, maps.source, maps.cross_source, maps.review):
        encoded = map_json(view)
        validator.validate(json.loads(encoded))
        decoded = KnowledgeMap.model_validate_json(encoded)
        assert map_json(decoded) == encoded
        assert map_markdown(decoded) == map_markdown(view)


@pytest.mark.parametrize(
    ("target", "field", "value", "error"),
    [
        ("edges", "object", example("node"), "absent node"),
        ("edges", "evidence", [example("ref")], "absent evidence"),
        ("evidence", "reference_id", example("ref"), "differs from its reference"),
        ("edges", "kind", "bogus", "Input should be"),
    ],
)
def test_invalid_map_links_are_refused(
    tmp_path: Path, target: str, field: str, value: object, error: str
) -> None:
    planted = planted_maps(tmp_path)
    maps = project_knowledge_maps(
        planted.snapshot, planted.catalog, planted.profile, planted.record()
    )
    payload = json.loads(map_json(maps.topic))
    payload[target][0][field] = value
    with pytest.raises(ValidationError, match=error):
        KnowledgeMap.model_validate_json(json.dumps(payload))


def test_markdown_escapes_payload_and_links_local_evidence(tmp_path: Path) -> None:
    planted = planted_maps(tmp_path)
    maps = project_knowledge_maps(
        planted.snapshot, planted.catalog, planted.profile, planted.record()
    )
    node, *others = maps.source.nodes
    hostile = node.model_copy(update={"label": "[click](https://example.com)\n<img src=x>"})
    rendered = map_markdown(maps.source.model_copy(update={"nodes": (hostile, *others)}))
    assert b"[click](https:" not in rendered
    assert b"<img" not in rendered
    assert b"&#91;click&#93;" in rendered
    for row in maps.source.evidence:
        assert f"(#{row.reference_id})".encode() in rendered
        assert f'id="{row.reference_id}"'.encode() in rendered
