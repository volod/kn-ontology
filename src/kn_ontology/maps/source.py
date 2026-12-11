"""Project the source hierarchy and the passages that contribute to each concept."""

from collections import defaultdict
from collections.abc import Iterable
from itertools import pairwise, product

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.knowledge_map import MapNode, node_id
from kn_ontology.contracts.passages import Passage
from kn_ontology.contracts.statement_set import ReviewedStatement
from kn_ontology.maps.graph import Graph, object_refs
from kn_ontology.maps.scope import ScopedInputs, endpoints


def add_sources(
    graph: Graph,
    scope: ScopedInputs,
    passages: Iterable[Passage],
    concepts: set[str],
    claims: Iterable[ReviewedStatement],
) -> None:
    parents: dict[tuple[str, str], set[str]] = defaultdict(set)
    by_ref: dict[str, list[str]] = defaultdict(list)
    for passage in passages:
        key = reference_id(passage.reference)
        path = _source_path(graph, passage, key)
        by_ref[key].append(path[-1])
        for parent, child in pairwise(path):
            parents[child, parent].add(key)
    for (child, parent), keys in parents.items():
        graph.link("structural", "parent", child, parent, keys)
    _add_mentions(graph, scope, concepts, by_ref)
    _add_support(graph, scope, claims, by_ref)


def _add_mentions(
    graph: Graph, scope: ScopedInputs, concepts: set[str], by_ref: dict[str, list[str]]
) -> None:
    for concept in sorted(concepts):
        target = node_id("concept", concept)
        refs = set().union(*(object_refs(scope.objects[key]) for key in scope.members(concept)))
        for key in refs:
            for passage_node in by_ref[key]:
                graph.link("mention", "mentions", passage_node, target, (key,))


def _add_support(
    graph: Graph,
    scope: ScopedInputs,
    claims: Iterable[ReviewedStatement],
    by_ref: dict[str, list[str]],
) -> None:
    for row in claims:
        targets = {node_id("concept", scope.concept(key)) for key in endpoints(row.statement)}
        for ref in row.statement.evidence:
            key = reference_id(ref)
            for passage_node, target in product(by_ref[key], targets):
                graph.link("mention", "supports", passage_node, target, (key,))


def _source_path(graph: Graph, passage: Passage, ref: str) -> list[str]:
    source = passage.reference.source_id
    document = passage.document_id
    path = [
        graph.add(
            MapNode(
                node_id=node_id("source", source),
                kind="source",
                label=source,
                record_id=source,
            )
        ),
        graph.add(
            MapNode(
                node_id=node_id("document", source, document),
                kind="document",
                label=document,
                record_id=document,
            )
        ),
    ]
    for depth, section in enumerate(passage.section_path, start=1):
        path.append(
            graph.add(
                MapNode(
                    node_id=node_id("section", source, document, *passage.section_path[:depth]),
                    kind="section",
                    label=section,
                    record_id=section,
                )
            )
        )
    path.append(
        graph.add(
            MapNode(
                node_id=node_id("passage", passage.passage_id),
                kind="passage",
                label=passage.key,
                record_id=passage.passage_id,
                evidence=(ref,),
                text=passage.text,
            )
        )
    )
    return path
