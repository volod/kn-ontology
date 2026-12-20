"""The evidenced term subgraph shared by graph export and vault SKOS."""

from kn_ontology.contracts.graph import (
    BookKnowledgeGraph,
    ConceptNode,
    GraphEdge,
    NativeScheme,
    ReferenceConcept,
    reference_identity,
)
from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings
from kn_ontology.contracts.term_candidates import BookTermCandidates
from kn_ontology.graph.terms import entity_nodes
from kn_ontology.keys import admit
from kn_ontology.port import EvidenceSource


def term_graph(
    source: EvidenceSource,
    ontology: BookOntology,
    candidates: BookTermCandidates,
    alignment: BookTaxonomyMappings | None,
    native: NativeScheme | None = None,
) -> BookKnowledgeGraph:
    """Build just the nodes and edges needed for the native SKOS scheme."""
    targets, mappings = _mapped(alignment)
    edges = [
        GraphEdge(
            kind=row.basis,
            relation=row.kind,
            subject=row.subject,
            object=row.object,
            evidence=row.evidence,
        )
        for row in ontology.relationships
    ]
    return BookKnowledgeGraph(
        source_sha256=source.source_sha256,
        scheme=native or NativeScheme(language=source.language()),
        nodes=sorted(
            [
                *(ConceptNode(node_id=row.concept_id, concept=row) for row in ontology.concepts),
                *entity_nodes(source, candidates),
                *targets,
            ],
            key=lambda row: row.node_id,
        ),
        edges=sorted([*edges, *mappings], key=edge_order),
    )


def _mapped(
    alignment: BookTaxonomyMappings | None,
) -> tuple[list[ConceptNode], list[GraphEdge]]:
    if alignment is None:
        return [], []
    schemes = {scheme.scheme_id: scheme for scheme in alignment.schemes}
    targets: dict[str, ConceptNode] = {}
    edges: list[GraphEdge] = []
    for row in alignment.mappings:
        if row.state != "accepted":
            continue
        node_id = reference_identity(row.scheme_id, row.reference_id).text
        node = ConceptNode(
            node_id=node_id,
            concept=ReferenceConcept(
                scheme=schemes[row.scheme_id],
                reference_id=row.reference_id,
                label=row.reference_label,
            ),
        )
        admit(targets, node_id, node)
        edges.append(
            GraphEdge(
                kind="mapped",
                relation=row.kind,
                subject=row.concept_id,
                object=node_id,
                evidence=row.evidence,
                mapping_id=row.mapping_id,
            )
        )
    return list(targets.values()), edges


def edge_order(edge: GraphEdge) -> tuple[str, str, str, str, str, int, int, str]:
    first = edge.evidence[0]
    return (
        edge.kind,
        edge.relation,
        edge.subject,
        edge.object,
        first.doc_id,
        first.char_start,
        first.char_end,
        edge.mapping_id or "",
    )
