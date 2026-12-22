"""Opt-in passage retrieval through accepted relationships in a scoped topic map."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain, islice
from typing import Final

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.passages import Passage
from kn_ontology.maps.neighborhood import neighborhood
from kn_ontology.maps.project import MapProjection

PASSAGE_LIMIT: Final = 10
GRAPH_SLOTS: Final = 4
SEED_HITS: Final = 2
MAX_ROOTS: Final = 2
MAX_HOPS: Final = 2
MAX_NODES: Final = 12
MAX_EDGES: Final = 20


@dataclass(frozen=True, slots=True)
class GraphOrigin:
    seed_passage_id: str
    root_node_id: str
    link_id: str


@dataclass(frozen=True, slots=True)
class ReviewedPassageHit:
    passage: Passage
    origin: GraphOrigin | None = None


class ReviewedExpansion:
    """Reserve up to four of ten slots in a lexical result for reviewed graph evidence."""

    def __init__(self, projection: MapProjection) -> None:
        self._index = projection.index
        self._topic = projection.topic
        passages = {row.passage_id: row for row in self._index.catalog.passages()}
        self._refs = {key: reference_id(row.reference) for key, row in passages.items()}
        self._evidence = {
            row.reference_id: passages[row.passage_id] for row in self._topic.evidence
        }
        self._roots: dict[str, list[str]] = defaultdict(list)
        # Roots and their evidence follow declared fields, so a slot limit never keeps a key.
        for node in sorted(self._topic.nodes, key=lambda row: (row.kind, row.label, row.record_id)):
            if node.kind == "concept":
                for ref in node.evidence:
                    self._roots[ref].append(node.node_id)

    def search(self, query: str) -> tuple[ReviewedPassageHit, ...]:
        baseline = tuple(
            ReviewedPassageHit(row.passage)
            for row in self._index.search(query, limit=PASSAGE_LIMIT).hits
        )
        prefix = baseline[: PASSAGE_LIMIT - GRAPH_SLOTS]
        seen = {self._refs[hit.passage.passage_id] for hit in prefix}
        added = tuple(islice(self._expand(baseline, seen), GRAPH_SLOTS))
        inserted = {self._refs[hit.passage.passage_id] for hit in added}
        backfill = tuple(
            hit
            for hit in baseline[len(prefix) :]
            if self._refs[hit.passage.passage_id] not in inserted
        )
        return (*prefix, *added, *backfill)[:PASSAGE_LIMIT]

    def _position(self, ref: str) -> tuple[str, int]:
        """A cited passage's place in the catalog: its source and its ordinal there."""
        passage = self._evidence[ref]
        return passage.reference.source_id, passage.ordinal

    def _seeds(self, hits: tuple[ReviewedPassageHit, ...]) -> Iterator[tuple[str, str]]:
        used: set[str] = set()
        for hit in hits[:SEED_HITS]:
            passage_id = hit.passage.passage_id
            for root in self._roots.get(self._refs[passage_id], ()):
                if root not in used:
                    used.add(root)
                    yield passage_id, root

    def _expand(
        self, baseline: tuple[ReviewedPassageHit, ...], seen: set[str]
    ) -> Iterator[ReviewedPassageHit]:
        for passage_id, root in islice(self._seeds(baseline), MAX_ROOTS):
            visited = neighborhood(
                self._topic, root, max_hops=MAX_HOPS, max_nodes=MAX_NODES, max_edges=MAX_EDGES
            )
            links = chain(
                ((node.node_id, node.evidence) for node in visited.nodes),
                ((edge.edge_id, edge.evidence) for edge in visited.edges),
            )
            for link_id, refs in links:
                for ref in sorted(refs, key=self._position):
                    if ref not in seen:
                        seen.add(ref)
                        yield ReviewedPassageHit(
                            self._evidence[ref], GraphOrigin(passage_id, root, link_id)
                        )
