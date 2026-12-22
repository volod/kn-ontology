"""Stable, bounded neighborhoods of an exported map."""

from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import islice

from kn_ontology.contracts.knowledge_map import KnowledgeMap, MapEdge, MapNode

DEFAULT_HOPS = 2
DEFAULT_NODES = 25
DEFAULT_EDGES = 50


@dataclass(frozen=True, slots=True)
class Neighborhood:
    nodes: tuple[MapNode, ...]
    edges: tuple[MapEdge, ...]


def neighborhood(
    view: KnowledgeMap,
    root: str,
    *,
    max_hops: int = DEFAULT_HOPS,
    max_nodes: int = DEFAULT_NODES,
    max_edges: int = DEFAULT_EDGES,
) -> Neighborhood:
    """Visit each node once, breadth first, ranking ties by kind, label and record ID.

    A budget keeps the first nodes and edges by that declared rank, never by key value.
    """
    if max_hops < 0 or max_nodes < 1 or max_edges < 0:
        raise ValueError("neighborhood needs nonnegative hops and edges and at least one node")
    nodes = {row.node_id: row for row in view.nodes}
    if root not in nodes:
        raise ValueError("neighborhood root is outside this map")
    order = sorted(nodes.values(), key=lambda row: (row.kind, row.label, row.record_id))
    rank = {row.node_id: index for index, row in enumerate(order)}
    adjacent: dict[str, set[str]] = defaultdict(set)
    for row in view.edges:
        adjacent[row.subject].add(row.object)
        adjacent[row.object].add(row.subject)
    reached = _walk(root, adjacent, rank, max_hops, max_nodes)
    edges = sorted(
        (row for row in view.edges if row.subject in reached and row.object in reached),
        key=lambda row: (rank[row.subject], rank[row.object], row.kind, row.relation),
    )
    return Neighborhood(tuple(nodes[key] for key in reached), tuple(islice(edges, max_edges)))


def _walk(
    root: str, adjacent: dict[str, set[str]], rank: dict[str, int], max_hops: int, max_nodes: int
) -> dict[str, int]:
    reached = {root: 0}
    queue = deque([root])
    while queue and len(reached) < max_nodes:
        key = queue.popleft()
        depth = reached[key] + 1
        if depth > max_hops:
            break
        for target in sorted(adjacent[key] - reached.keys(), key=rank.__getitem__):
            reached[target] = depth
            queue.append(target)
            if len(reached) == max_nodes:
                break
    return reached
