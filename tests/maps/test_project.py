from pathlib import Path

import pytest

from kn_ontology.contracts.knowledge_map import MapNode, node_id
from kn_ontology.contracts.profiles import profile_ref
from kn_ontology.contracts.statement_set import make_identity
from kn_ontology.contracts.statements import ObjectMapping
from kn_ontology.maps.neighborhood import neighborhood
from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.testing.knowledge_maps import (
    CITATION,
    PULSE_OBJECT,
    SETUP,
    THERMAL_OBJECT,
    WARNING,
    MapFixture,
)
from kn_ontology.testing.passages import PULSE, THERMAL
from kn_ontology.testing.profiles import PROBE_CONCEPT, planted_scheme
from kn_ontology.testing.statements import decide


def _detector(projection: MapProjection) -> MapNode:
    return next(row for row in projection.topic.nodes if row.label == "Detector")


def test_identity_and_citations_shared_by_views(projection: MapProjection) -> None:
    detector = _detector(projection)
    others = (projection.source, projection.cross_source, projection.review)
    assert all(
        next(node for node in view.nodes if node.node_id == detector.node_id).record_id
        == detector.record_id
        for view in others
    )
    members = {
        node.node_id: node for node in projection.cross_source.nodes if node.kind == "member"
    }
    anchors = {row.reference_id: row for row in projection.cross_source.evidence}
    assert {row.record_id for row in members.values()} == {PULSE_OBJECT, THERMAL_OBJECT}
    assert len(members) == len(projection.cross_source.edges) == 2
    for edge in projection.cross_source.edges:
        assert edge.subject == detector.node_id
        assert members[edge.object].evidence == edge.evidence
    assert {anchors[key].reference.source_id for key in detector.evidence} == {PULSE, THERMAL}
    assert {row.citation for row in anchors.values() if row.reference.source_id == PULSE} == {
        CITATION
    }
    assert any(row.label == "troubleshooting" for row in projection.source.nodes)


def test_neighborhood_budget_and_cycle(projection: MapProjection) -> None:
    detector = _detector(projection)
    root = detector.node_id
    topic = projection.topic
    expected = {
        root,
        node_id("concept", SETUP),
        node_id("concept", WARNING),
        next(row.node_id for row in topic.nodes if row.kind == "literal"),
    }
    bounded = neighborhood(topic, root, max_hops=1, max_nodes=2, max_edges=1)
    assert [row.node_id for row in bounded.nodes] == [root, min(expected - {root})]
    assert len(bounded.edges) == 1
    cycle = neighborhood(topic, root, max_hops=100)
    assert [row.node_id for row in cycle.nodes] == [root, *sorted(expected - {root})]
    assert len(cycle.edges) == 4
    assert neighborhood(topic, root, max_hops=0).nodes == (detector,)
    assert not neighborhood(topic, root, max_edges=0).edges


@pytest.mark.parametrize("hops,nodes,edges", [(-1, 1, 1), (0, 0, 1), (0, 1, -1)])
def test_invalid_traversal_budgets(
    projection: MapProjection, hops: int, nodes: int, edges: int
) -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        neighborhood(projection.topic, "outside", max_hops=hops, max_nodes=nodes, max_edges=edges)


def test_unknown_root_and_unrelated_profile_are_refused(
    planted: MapFixture, projection: MapProjection
) -> None:
    with pytest.raises(ValueError, match="outside"):
        neighborhood(projection.topic, "outside")
    profile = planted.profile.model_copy(update={"label": "Another profile digest"})
    assert profile_ref(profile) != profile_ref(planted.profile)
    with pytest.raises(ValueError, match="same profile"):
        project_knowledge_maps(planted.snapshot, planted.catalog, profile, planted.record())


def test_reference_must_match_snapshot_manifest(planted: MapFixture) -> None:
    catalog = planted.catalog
    first = catalog.partitions[0]
    passage = first.passages[0]
    bad = passage.model_copy(
        update={"reference": passage.reference.model_copy(update={"artifact_sha256": "0" * 64})}
    )
    broken = first.model_copy(update={"passages": (bad, *first.passages[1:])})
    bad_catalog = catalog.model_copy(update={"partitions": (broken, *catalog.partitions[1:])})
    with pytest.raises(ValueError, match="snapshot manifest"):
        project_knowledge_maps(planted.snapshot, bad_catalog, planted.profile, planted.record())
    wrong_snapshot = catalog.model_copy(update={"snapshot_id": "snap-" + "0" * 64})
    with pytest.raises(ValueError, match="same snapshot"):
        project_knowledge_maps(planted.snapshot, wrong_snapshot, planted.profile, planted.record())
    wrong_partition = first.model_copy(update={"revision_id": "rev-" + "0" * 64})
    bad_catalog = catalog.model_copy(
        update={"partitions": (wrong_partition, *catalog.partitions[1:])}
    )
    with pytest.raises(ValueError, match="snapshot revision"):
        project_knowledge_maps(planted.snapshot, bad_catalog, planted.profile, planted.record())


def test_mapping_and_review_identity_labels_are_distinct(
    planted: MapFixture, tmp_path: Path
) -> None:
    scheme = planted_scheme(tmp_path)
    profile = planted.profile.model_copy(update={"schemes": [scheme.metadata]})
    mapping = ObjectMapping(
        scheme_id=scheme.metadata.scheme_id,
        reference_id=PROBE_CONCEPT,
        kind="exactMatch",
        state="accepted",
    )
    objects = [
        row.model_copy(update={"mappings": [mapping]})
        if row.object_id in {PULSE_OBJECT, THERMAL_OBJECT}
        else row
        for row in planted.record(include_hidden=False).objects
    ]
    rejected = make_identity("A proposed connection", [SETUP, WARNING])
    record = build_statement_set(
        profile,
        objects,
        [],
        identities=[rejected],
        schemes=[scheme],
        decisions=[decide(rejected.identity_id, "rejected", "2026-04-02", "Different concepts")],
    ).record
    maps = project_knowledge_maps(planted.snapshot, planted.catalog, profile, record)
    assert [edge.relation for edge in maps.cross_source.edges] == ["exactMatch", "exactMatch"]
    assert b'"state": "rejected"' not in map_json(maps.cross_source)
    assert b'"state": "rejected"' in map_json(maps.review)
    assert b"Different concepts" in map_markdown(maps.review)


def test_review_link_survives_a_change_in_statement_state(planted: MapFixture) -> None:
    proposed, accepted = (
        project_knowledge_maps(
            planted.snapshot,
            planted.catalog,
            planted.profile,
            planted.record(accept_cycle=state),
        )
        for state in (False, True)
    )
    before = {
        edge.edge_id: edge.claim.reviewed.state for edge in proposed.review.edges if edge.claim
    }
    after = {
        edge.edge_id: edge.claim.reviewed.state for edge in accepted.review.edges if edge.claim
    }
    assert before.keys() == after.keys()
    changed = [key for key in before if before[key] != after[key]]
    assert len(changed) == 1
    key = changed[0]
    assert (before[key], after[key]) == ("proposed", "accepted")
    assert f'id="{key}"'.encode() in map_markdown(proposed.review)
    assert f'id="{key}"'.encode() in map_markdown(accepted.review)


def test_equal_labels_keep_independent_concept_ids(planted: MapFixture) -> None:
    original = planted.record(include_hidden=False)
    homonyms = [
        row.model_copy(update={"label": "Sensor"})
        for row in original.objects
        if row.object_id in {PULSE_OBJECT, THERMAL_OBJECT}
    ]
    record = build_statement_set(planted.profile, homonyms, []).record
    maps = project_knowledge_maps(planted.snapshot, planted.catalog, planted.profile, record)
    assert {node.node_id for node in maps.topic.nodes} == {
        node_id("concept", PULSE_OBJECT),
        node_id("concept", THERMAL_OBJECT),
    }
    assert not maps.cross_source.edges


def test_visible_supersession_links_to_replacement(planted: MapFixture) -> None:
    maps = project_knowledge_maps(
        planted.snapshot, planted.wider, planted.profile, planted.record()
    )
    old = next(
        edge.claim.reviewed
        for edge in maps.review.edges
        if edge.claim and edge.claim.reviewed.state == "superseded"
    )
    new = next(
        edge
        for edge in maps.review.edges
        if edge.claim and edge.claim.reviewed.statement.statement_id == old.superseded_by
    )
    assert f"[Replacement statement](#{new.edge_id})".encode() in map_markdown(maps.review)
