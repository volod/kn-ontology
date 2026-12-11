import pytest

from kn_ontology.contracts.knowledge_map import KnowledgeMap
from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.testing.knowledge_maps import (
    FIELDWORK,
    HIDDEN_PROJECT,
    INSTRUMENTS,
    PROJECT,
    STATUS,
    MapFixture,
)
from kn_ontology.testing.passages import (
    PULSE,
    THERMAL,
    WITHHELD,
    WITHHELD_ALIAS,
    WITHHELD_TOKEN,
)


def _views(maps: MapProjection) -> tuple[KnowledgeMap, ...]:
    return maps.topic, maps.source, maps.cross_source, maps.review


def test_audience_filter_matches_clean_projection(
    planted: MapFixture, projection: MapProjection
) -> None:
    clean = project_knowledge_maps(
        planted.snapshot,
        planted.catalog,
        planted.profile,
        planted.record(include_hidden=False),
    )
    for actual, expected in zip(_views(projection), _views(clean), strict=True):
        assert map_json(actual) == map_json(expected)
        assert map_markdown(actual) == map_markdown(expected)
        assert {row.reference.source_id for row in actual.evidence} <= {
            PULSE,
            THERMAL,
            "planted:field-notes",
        }
    wide = project_knowledge_maps(
        planted.snapshot, planted.wider, planted.profile, planted.record()
    )
    for text in (WITHHELD_TOKEN, WITHHELD_ALIAS):
        assert projection.index.search(text).total == clean.index.search(text).total == 0
        assert wide.index.search(text).total == 2
    search = "sensor pulse probe"
    assert projection.index.search(search) == clean.index.search(search)
    assert projection.index.search(search).hits[0].passage.reference.source_id == PULSE
    assert wide.index.search(search).hits[0].passage.reference.source_id == WITHHELD
    assert any(row.value == HIDDEN_PROJECT for row in wide.topic.facets)


def test_facet_selection_is_scoped_before_counts_and_ranking(planted: MapFixture) -> None:
    maps = project_knowledge_maps(
        planted.snapshot,
        planted.catalog,
        planted.profile,
        planted.record(),
        facets={PROJECT: (FIELDWORK, INSTRUMENTS), STATUS: ("open",)},
    )
    assert [(row.facet, row.value, row.count) for row in maps.topic.facets] == [
        (STATUS, "open", 1),
        (PROJECT, INSTRUMENTS, 1),
    ]
    assert maps.index.search("").passage_count == 2
    assert maps.index.search("pulse probe", languages={"EN"}).passage_count == 2
    assert maps.index.search("Sensor").total == 0
    assert maps.index.search("pulse probe", source_ids={THERMAL}).total == 1
    assert len(maps.topic.edges) == len(maps.review.edges) - len(maps.cross_source.edges) == 1


def test_reusing_facet_filtered_catalog_does_not_poison_a_full_rebuild(planted: MapFixture) -> None:
    maps = project_knowledge_maps(
        planted.snapshot,
        planted.catalog,
        planted.profile,
        planted.record(),
        facets={PROJECT: (INSTRUMENTS,)},
    )
    assert maps.index.search("").passage_count < sum(
        len(row.passages) for row in planted.catalog.partitions
    )
    rebuilt = build_passage_catalog(
        planted.snapshot,
        planted.publisher,
        planted.scope,
        completeness="complete",
        reuse=maps.index.catalog,
    )
    assert catalog_bytes(rebuilt) == catalog_bytes(planted.catalog)


def test_no_match_and_partial_scope_stay_distinct(planted: MapFixture) -> None:
    partial = planted.catalog.model_copy(update={"declared_completeness": "partial"})
    maps = project_knowledge_maps(
        planted.snapshot,
        partial,
        planted.profile,
        planted.record(),
        facets={PROJECT: ()},
    )
    assert all(
        view.completeness == "partial" and not view.nodes and not view.facets
        for view in _views(maps)
    )
    assert maps.index.search("sensor").completeness == "partial"
    assert maps.index.search("sensor").passage_count == 0


@pytest.mark.parametrize("facets", [{"project": ["fieldwork"]}, {PROJECT: "fieldwork"}])
def test_malformed_facet_selections_fail(
    planted: MapFixture, facets: dict[str, str | list[str]]
) -> None:
    with pytest.raises(ValueError, match="facet"):
        project_knowledge_maps(
            planted.snapshot,
            planted.catalog,
            planted.profile,
            planted.record(),
            facets=facets,
        )
