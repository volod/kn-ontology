"""Run the planted knowledge map projections and save reproducible acceptance artifacts."""

import argparse
import logging
from pathlib import Path

from pydantic import TypeAdapter

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import EvidenceAnchor, TextEvidence, reference_id
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.knowledge_map import KnowledgeMap, node_id
from kn_ontology.maps.neighborhood import neighborhood
from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.passages.search import PassageSearchResult
from kn_ontology.testing.knowledge_maps import (
    CITATION,
    FIELDWORK,
    HIDDEN_GROUP,
    HIDDEN_PROJECT,
    INSTRUMENTS,
    PROJECT,
    SECRET_CITATION,
    SETUP,
    WARNING,
    MapFixture,
    planted_maps,
)
from kn_ontology.testing.passages import (
    PULSE,
    PULSE_ALIASES,
    WITHHELD,
    WITHHELD_ALIAS,
    WITHHELD_TOKEN,
)

LOGGER = logging.getLogger(__name__)
RESULT_SCHEMA = TypeAdapter(dict[str, PassageSearchResult])


def _views(projection: MapProjection) -> tuple[KnowledgeMap, ...]:
    return projection.topic, projection.source, projection.cross_source, projection.review


def _exports(projection: MapProjection) -> dict[str, bytes]:
    return {
        f"{view.kind}.{extension}": renderer(view)
        for view in _views(projection)
        for extension, renderer in (("json", map_json), ("md", map_markdown))
    }


def _queries(projection: MapProjection) -> dict[str, PassageSearchResult]:
    return {
        name: projection.index.search(query)
        for name, query in (
            ("probe", "sensor pulse probe"),
            ("alias", PULSE_ALIASES[0]),
            ("withheld-text", WITHHELD_TOKEN),
            ("withheld-alias", WITHHELD_ALIAS),
        )
    }


def _anchors_match(projection: MapProjection, fixture: MapFixture) -> bool:
    resolver = EvidenceResolver(
        fixture.publisher.history(), fixture.publisher, {"text": TextResolver()}, lambda _: True
    )
    passages = {
        row.passage_id: row
        for partition in fixture.catalog.partitions
        for row in partition.passages
    }
    cited = []
    for row in projection.source.evidence:
        answer = resolver.resolve(row.reference)
        found = passages[row.passage_id]
        if not (
            isinstance(answer, EvidenceAnchor)
            and isinstance(answer.evidence, TextEvidence)
            and answer.current
            and answer.evidence.text == found.text
            and answer.reference_id == reference_id(found.reference)
        ):
            return False
        if row.reference.source_id == PULSE:
            cited.append(row.citation)
    return bool(cited) and set(cited) == {CITATION}


def _neighborhood_matches(projection: MapProjection, changed: MapProjection) -> bool:
    view = projection.topic
    root = next(row.node_id for row in view.nodes if row.label == "Detector")
    slice_ = neighborhood(view, root, max_hops=1, max_nodes=2, max_edges=1)
    neighbors = sorted([node_id("concept", SETUP), node_id("concept", WARNING)])
    cycle = neighborhood(view, root, max_hops=20)
    changed_graph = neighborhood(changed.topic, root, max_hops=1, max_nodes=3)
    return (
        [row.node_id for row in slice_.nodes] == [root, neighbors[0]]
        and len(slice_.edges) == 1
        and len({row.node_id for row in cycle.nodes}) == 4
        and [row.node_id for row in changed_graph.nodes]
        == [
            root,
            *sorted(
                (
                    node_id("concept", SETUP),
                    *(row.node_id for row in changed.topic.nodes if row.kind == "literal"),
                )
            ),
        ]
    )


def _maps_match(projection: MapProjection, filtered: MapProjection) -> bool:
    same_identity = {
        tuple(row.node_id for row in view.nodes if row.kind == "concept")
        for view in _views(projection)
    }
    projects = {row.value: row.count for row in projection.topic.facets if row.facet == PROJECT}
    narrowed = [row.value for row in filtered.topic.facets if row.facet == PROJECT]
    return (
        len(same_identity) == 1
        and {edge.relation for edge in projection.source.edges}
        == {"mentions", "supports", "parent"}
        and len(projection.cross_source.edges) == 2
        and projects == {FIELDWORK: 1, INSTRUMENTS: 3}
        and narrowed == [INSTRUMENTS]
        and filtered.index.search("").passage_count == 4
    )


def _review_matches(projection: MapProjection) -> bool:
    states = [row.claim.reviewed.state for row in projection.review.edges if row.claim is not None]
    return (
        states.count("proposed") == 1
        and len(projection.review.conflicts) == 1
        and all(
            row.claim.reviewed.state == "accepted" for row in projection.topic.edges if row.claim
        )
        and b"model inference" in map_markdown(projection.review)
        and b"Conflicting status claims" in map_markdown(projection.review)
    )


def _withheld_absent(projection: MapProjection, clean: MapProjection, wide: MapProjection) -> bool:
    results = _queries(projection)
    wide_results = _queries(wide)
    exports = b"".join(_exports(projection).values())
    return (
        _exports(projection) == _exports(clean)
        and results == _queries(clean)
        and all(
            token.encode("ascii") not in exports
            for token in (
                WITHHELD,
                WITHHELD_TOKEN,
                WITHHELD_ALIAS,
                SECRET_CITATION,
                HIDDEN_GROUP,
                HIDDEN_PROJECT,
            )
        )
        and results["withheld-text"].total == results["withheld-alias"].total == 0
        and results["probe"].hits[0].passage.reference.source_id == PULSE
        and wide_results["withheld-text"].total == 2
        and wide_results["withheld-alias"].total == 2
        and wide_results["probe"].hits[0].passage.reference.source_id == WITHHELD
    )


def run(out: Path) -> dict[str, object]:
    fixture = planted_maps(out / "store")
    replay = planted_maps(out / "replay-store", reverse=True)
    record = fixture.record()

    def project(fixture: MapFixture, *, variant: str = "default") -> MapProjection:
        return project_knowledge_maps(
            fixture.snapshot,
            fixture.wider if variant == "wider" else fixture.catalog,
            fixture.profile,
            fixture.record(
                include_hidden=variant != "clean",
                accept_cycle=variant != "unaccepted",
                reverse=variant == "replay",
            ),
            facets={PROJECT: [INSTRUMENTS]} if variant == "filtered" else None,
        )

    base = project(fixture)
    wide, filtered, changed = (
        project(fixture, variant=key) for key in ("wider", "filtered", "unaccepted")
    )
    reused = build_passage_catalog(
        fixture.snapshot,
        fixture.publisher,
        fixture.scope,
        completeness="complete",
        reuse=fixture.wider,
    )
    from_reuse = project_knowledge_maps(fixture.snapshot, reused, fixture.profile, record)
    checks = {
        "same_identity_and_facets": _maps_match(base, filtered),
        "bounded_neighborhood_and_acceptance": _neighborhood_matches(base, changed),
        "exact_anchors_and_citations": _anchors_match(base, fixture),
        "uncertain_claims_labeled": _review_matches(base),
        "withheld_inputs_absent": _withheld_absent(base, project(fixture, variant="clean"), wide),
        "reordered_replay_identical": _exports(base) == _exports(project(replay, variant="replay")),
        "reused_passages_identical": _exports(base) == _exports(from_reuse)
        and _queries(base) == _queries(from_reuse),
    }
    for name, projection in (
        ("default", base),
        ("faceted", filtered),
        ("relation-proposed", changed),
    ):
        folder = out / name
        folder.mkdir()
        for artifact, content in _exports(projection).items():
            (folder / artifact).write_bytes(content)
        search = RESULT_SCHEMA.dump_python(_queries(projection), mode="json")
        (folder / "queries.json").write_bytes(json_bytes(search))
    report = {
        "passed": all(checks.values()),
        "snapshot_id": fixture.snapshot.snapshot_id,
        "checks": checks,
    }
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new folder for stores and reports")
    out = parser.parse_args().out
    if out.exists() and any(out.iterdir()):
        LOGGER.error("Output folder is not empty: %s", out)
        return 1
    report = run(out)
    LOGGER.info("Wrote %s", out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
