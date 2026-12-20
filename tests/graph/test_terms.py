import pytest
from pydantic import ValidationError
from rdflib import DCTERMS, SKOS, Graph, Literal

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.graph import BookKnowledgeGraph, GraphEdge, StructureNode
from kn_ontology.graph.native import term_graph
from kn_ontology.graph.skos import skos_turtle
from kn_ontology.graph.terms import entity_edges, entity_nodes, mention_edges
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Span, TermClaim
from kn_ontology.testing import MemoryEvidenceSource, markdown_document, planted_source
from tests.keys.fixtures import example


def test_section_links_keep_printed_mentions_and_entity_definitions() -> None:
    original, claims = planted_source()
    source = MemoryEvidenceSource.from_documents(
        *original.docs,
        markdown_document("acronyms", "DPI: Detector Pulse Integrator", "acronyms"),
        markdown_document("duplicate", "Sensor", tainted=True),
        markdown_document("marked", "Sensor[?]", markers=((6, 9),)),
    )
    book = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    sections = {doc.doc_id: f"section:{doc.doc_id}" for doc in source.docs}
    (entity,) = entity_nodes(source, candidates)
    assert (entity.label, entity.definition) == ("DPI", "Detector Pulse Integrator")
    assert {row.role for row in entity.evidence} == {"term", "definition"}
    (entity_use,) = entity_edges([entity], sections)
    assert entity_use.subject == sections["acronyms"]
    assert entity_use.object == entity.node_id
    assert [span.role for span in entity_use.evidence] == ["term"]

    mentions = list(mention_edges(source, book.concepts, sections))
    assert {row.subject for row in mentions} == {sections["pulse-body.md"]}
    probe = next(row for row in book.concepts if row.label == "Pulse probe")
    printed = next(doc.text for doc in source.docs if doc.doc_id == "pulse-body.md")
    cited = next(row.evidence for row in mentions if row.object == probe.concept_id)
    assert {printed[span.char_start : span.char_end] for span in cited} == {
        "Pulse probe",
        "Pulse detector",
    }
    native = term_graph(source, book, candidates, None)
    graph = BookKnowledgeGraph(
        source_sha256=source.source_sha256,
        scheme=native.scheme,
        nodes=[
            *native.nodes,
            *(
                StructureNode(
                    node_id=section,
                    structure_id=doc_id,
                    label=doc_id,
                    level="section",
                    pdf_start=1,
                    pdf_end=1,
                )
                for doc_id, section in sections.items()
            ),
        ],
        edges=[*native.edges, *mentions, entity_use],
        licence="redistributable",
    )
    rdf = Graph().parse(data=skos_turtle(graph), format="turtle")
    (resource,) = rdf.subjects(SKOS.notation, Literal("DPI"))
    assert rdf.value(resource, SKOS.definition) == Literal(entity.definition, lang="en")
    assert list(rdf.objects(None, DCTERMS.accessRights)) == [Literal("redistributable")]


def test_graph_omits_mentions_of_an_ambiguous_headword() -> None:
    original, claims = planted_source()
    glossary = markdown_document("other", "Sensor: Another definition.", "glossary")
    source = MemoryEvidenceSource.from_documents(*original.docs, glossary)
    claims.terms.append(
        TermClaim(
            Span(glossary, 0, 6), "glossary", "glossary", Span(glossary, 8, len(glossary.text))
        )
    )
    ambiguous = assemble_ontology(source, claims)
    sections = {doc.doc_id: f"section:{doc.doc_id}" for doc in source.docs}
    sensor_ids = {row.concept_id for row in ambiguous.concepts if row.label == "Sensor"}
    assert len(sensor_ids) == 2
    mentioned = {row.object for row in mention_edges(source, ambiguous.concepts, sections)}
    assert mentioned and sensor_ids.isdisjoint(mentioned)


@pytest.mark.parametrize(
    ("updates", "error"),
    [
        ({"kind": "structural"}, "relation does not match"),
        ({"mapping_id": example("m")}, "only mapped edges"),
        ({"kind": "structural", "relation": "cross-reference"}, "target span"),
        ({"object": "missing"}, "edge endpoints"),
    ],
)
def test_graph_refuses_incompatible_edge_shape_or_endpoints(
    updates: dict[str, str], error: str
) -> None:
    source, claims = planted_source()
    book = assemble_ontology(source, claims)
    graph = term_graph(source, book, collect_candidates(source, CandidateConfig(), claims), None)
    raw = graph.model_dump()
    raw["edges"][0].update(updates)
    with pytest.raises(ValidationError, match=error):
        BookKnowledgeGraph.model_validate(raw)


def test_cross_reference_needs_a_nonempty_target() -> None:
    source, _ = planted_source()
    evidence = source.docs[1].evidence(0, 8, "cross-reference", "printed-reference")
    target = {"doc_id": "destination", "block_id": "block", "char_start": 10, "char_end": 15}
    edge = {
        "kind": "structural",
        "relation": "cross-reference",
        "subject": "first",
        "object": "second",
        "evidence": evidence,
        "reference_target": target,
    }
    parsed = GraphEdge.model_validate(edge).reference_target
    assert parsed is not None and parsed.char_end == 15
    target["char_end"] = 10
    with pytest.raises(ValidationError, match="reference target span is empty"):
        GraphEdge.model_validate(edge)
