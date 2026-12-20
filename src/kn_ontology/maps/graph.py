"""Assemble local map nodes and edges without duplicating their evidence."""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.knowledge_map import (
    MapAlignment,
    MapClaim,
    MapEdge,
    MapEdgeKind,
    MapNode,
    claim_edge_id,
    edge_id,
    node_id,
)
from kn_ontology.contracts.statement_set import ReviewDecision, ReviewedIdentity, ReviewedStatement
from kn_ontology.contracts.statements import LiteralValue, ProducerObject
from kn_ontology.keys import admit
from kn_ontology.maps.facets import literal_label
from kn_ontology.maps.scope import ScopedInputs, endpoints


@dataclass
class Graph:
    """One projection's assembly state. A repeated key must repeat the same record."""

    nodes: dict[str, MapNode] = field(default_factory=dict)
    edges: dict[str, MapEdge] = field(default_factory=dict)

    def add(self, row: MapNode) -> str:
        admit(self.nodes, row.node_id, row)
        return row.node_id

    def link(
        self,
        kind: MapEdgeKind,
        relation: str,
        subject: str,
        target: str,
        evidence: Collection[str],
        *,
        claim: MapClaim | None = None,
    ) -> None:
        key = (
            edge_id(relation, subject, target)
            if claim is None
            else claim_edge_id(claim.reviewed.statement.statement_id)
        )
        row = MapEdge(
            edge_id=key,
            kind=kind,
            relation=relation,
            subject=subject,
            object=target,
            evidence=tuple(sorted(set(evidence))),
            claim=claim,
        )
        admit(self.edges, key, row)

    def references(self) -> set[str]:
        refs = {key for row in self.nodes.values() for key in row.evidence}
        refs.update(key for row in self.edges.values() for key in row.evidence)
        return refs


def object_refs(row: ProducerObject) -> set[str]:
    return {reference_id(ref) for ref in row.evidence}


def concept_ids(
    scope: ScopedInputs, claims: Iterable[ReviewedStatement], *, filtered: bool
) -> set[str]:
    objects = (
        {key for row in claims for key in endpoints(row.statement)} if filtered else scope.objects
    )
    return {scope.concept(key) for key in objects}


def add_concepts(graph: Graph, scope: ScopedInputs, concepts: Collection[str]) -> None:
    for key in sorted(concepts):
        row = scope.identities.get(key)
        label = scope.objects[key].label if row is None else row.identity.label
        refs = set().union(*(object_refs(scope.objects[item]) for item in scope.members(key)))
        graph.add(
            MapNode(
                node_id=node_id("concept", key),
                kind="concept",
                label=label,
                record_id=key,
                evidence=tuple(sorted(refs)),
            )
        )


def add_claims(
    graph: Graph,
    scope: ScopedInputs,
    claims: Iterable[ReviewedStatement],
    decisions: Mapping[str, ReviewDecision],
) -> None:
    for row in claims:
        statement = row.statement
        subject = node_id("concept", scope.concept(statement.subject))
        value = statement.value
        if isinstance(value, LiteralValue):
            target = graph.add(
                MapNode(
                    node_id=node_id("literal", statement.statement_id),
                    kind="literal",
                    label=literal_label(value),
                    record_id=statement.statement_id,
                )
            )
        else:
            target = node_id("concept", scope.concept(value.object_id))
        graph.link(
            "asserted" if row.state == "accepted" else "review",
            statement.property,
            subject,
            target,
            [reference_id(ref) for ref in statement.evidence],
            claim=MapClaim(reviewed=row, decisions=tuple(decisions[key] for key in row.decisions)),
        )


def add_alignments(
    graph: Graph,
    scope: ScopedInputs,
    concepts: set[str],
    decisions: Mapping[str, ReviewDecision],
    *,
    review: bool,
) -> None:
    for row in scope.identities.values():
        members = [scope.objects[key] for key in row.identity.members]
        if review:
            if any(scope.concept(item.object_id) not in concepts for item in members):
                continue
        elif (
            row.state != "accepted"
            or row.identity.identity_id not in concepts
            or len({ref.source_id for item in members for ref in item.evidence}) < 2
        ):
            continue
        _add_alignment(graph, row, members, decisions)


def _add_alignment(
    graph: Graph,
    row: ReviewedIdentity,
    members: list[ProducerObject],
    decisions: Mapping[str, ReviewDecision],
) -> None:
    key = row.identity.identity_id
    alignment = MapAlignment(
        reviewed=row, decisions=tuple(decisions[item] for item in row.decisions)
    )
    if row.state == "accepted":
        hub = node_id("concept", key)
        graph.nodes[hub] = graph.nodes[hub].model_copy(update={"alignment": alignment})
    else:
        hub = graph.add(
            MapNode(
                node_id=node_id("concept", key),
                kind="alignment",
                record_id=key,
                label=row.identity.label,
                alignment=alignment,
            )
        )
    for member in members:
        refs = object_refs(member)
        target = graph.add(
            MapNode(
                node_id=node_id("member", member.object_id),
                kind="member",
                record_id=member.object_id,
                label=member.label,
                evidence=tuple(sorted(refs)),
            )
        )
        kind: MapEdgeKind = "review"
        relation = "member"
        if row.state == "accepted":
            kind = "structural"
            if row.identity.basis == "mapping":
                kind, relation = "mapped", "exactMatch"
        graph.link(kind, relation, hub, target, refs)
