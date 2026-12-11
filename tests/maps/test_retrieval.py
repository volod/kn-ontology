from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.maps.retrieval import ReviewedExpansion
from kn_ontology.testing.knowledge_maps import INSTRUMENTS, PROJECT, STATUS, MapFixture
from kn_ontology.testing.passages import NOTES, THERMAL, WITHHELD_TOKEN


def test_expansion_traces_a_reviewed_neighbor(projection: MapProjection) -> None:
    search = ReviewedExpansion(projection)
    hits = search.search("pulse")
    by_id = {row.passage.passage_id: row for row in hits}
    warning = next(hit for hit in hits if hit.passage.reference.source_id == NOTES)
    assert warning.origin is not None
    seed = by_id[warning.origin.seed_passage_id]
    assert seed.origin is None
    node = next(node for node in projection.topic.nodes if node.node_id == warning.origin.link_id)
    assert node.label == "Field warning"
    assert any(hit.passage.reference.source_id == THERMAL for hit in hits)
    assert search.search(WITHHELD_TOKEN) == ()
    assert search.search("") == ()


def test_expansion_uses_the_faceted_catalog(planted: MapFixture) -> None:
    maps = project_knowledge_maps(
        planted.snapshot,
        planted.catalog,
        planted.profile,
        planted.record(),
        facets={PROJECT: (INSTRUMENTS,), STATUS: ("open",)},
    )
    hits = ReviewedExpansion(maps).search("pulse")
    assert len(hits) == 2
    assert {hit.passage.reference.source_id for hit in hits} == {THERMAL, "planted:pulse-book"}
    assert maps.index.search("pulse").hits[0].passage == hits[0].passage
