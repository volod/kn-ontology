from pathlib import Path

from kn_ontology.contracts.catalog import published_families
from kn_ontology.devtools.contracts import check, generate


def test_schema_drift_checks_missing_changed_and_unregistered_files(tmp_path: Path) -> None:
    assert len(check(tmp_path)) == len(published_families())
    generate(tmp_path)
    assert not check(tmp_path)

    ontology = "kn-ontology.ontology/1.0.0.schema.json"
    graph = "kn-ontology.knowledge-graph/1.0.0.schema.json"
    unregistered = "kn-ontology.ontology/0.1.0.schema.json"
    (tmp_path / ontology).write_bytes(b"{}")
    (tmp_path / graph).unlink()
    (tmp_path / unregistered).write_bytes(b"{}")
    assert check(tmp_path) == [graph, unregistered, ontology]
