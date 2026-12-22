"""Deterministic ASCII Turtle for the native scheme and accepted mappings."""

import json
import re
from collections.abc import Iterator
from urllib.parse import quote

from kn_ontology.contracts.graph import (
    BookKnowledgeGraph,
    ConceptNode,
    EntityNode,
    GraphEdge,
    ReferenceConcept,
)
from kn_ontology.contracts.ontology import Concept
from kn_ontology.port import source_citation

_NS = "urn:book-ocr:ontology:"
_PREFIXES = f"@prefix bocr: <{_NS}> .\n@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
# Declared only when the scheme carries a redistribution class or a source citation, so an export
# without either is unchanged.
_DCTERMS = "@prefix dcterms: <http://purl.org/dc/terms/> .\n"
_ABSOLUTE_IRI = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*:[^\x00-\x20<>"{}|^\\\x60]*$')
_NON_ASCII = re.compile(r"[^\x00-\x7e]")
_NOTATIONS = frozenset({"acronym", "symbol", "unit"})


def skos_turtle(graph: BookKnowledgeGraph, *, citation: str | None = None) -> str:
    """Serialize native terms, their relations, and links to reviewed reference concepts.

    A term's IRI is the namespace and its key's text form; the native scheme's IRI is specific
    to the source. A producer's source ``citation`` names the source on the native scheme.
    """
    citation = source_citation(citation)
    root = f"{_NS}{graph.source_sha256}:"
    scheme = f"<{root}{graph.scheme.scheme_id}>"
    language = graph.scheme.language
    triples = {
        (scheme, "a", "skos:ConceptScheme"),
        (scheme, "bocr:verificationState", _literal(graph.scheme.verification)),
    }
    if graph.licence is not None:
        triples.add((scheme, "dcterms:accessRights", _literal(graph.licence)))
    if citation is not None:
        triples.add((scheme, "dcterms:bibliographicCitation", _literal(citation)))
    terms: dict[str, str] = {}
    references: dict[str, str] = {}
    for node in graph.nodes:
        if isinstance(node, ConceptNode) and isinstance(node.concept, ReferenceConcept):
            references[node.node_id] = _reference_iri(node.concept)
        elif isinstance(node, (ConceptNode, EntityNode)):
            subject = f"<{_NS}{node.node_id}>"
            terms[node.node_id] = subject
            triples.add((subject, "a", "skos:Concept"))
            triples.add((subject, "skos:inScheme", scheme))
            triples.update((subject, prop, obj) for prop, obj in _labels(node, language))
    for edge in graph.edges:
        triples.update(_relations(edge, terms, references))
    dcterms = graph.licence is not None or citation is not None
    prefixes = _PREFIXES + (_DCTERMS if dcterms else "")
    return prefixes + "\n" + "".join(f"{s} {p} {o} .\n" for s, p, o in sorted(triples))


def _labels(node: ConceptNode | EntityNode, language: str) -> Iterator[tuple[str, str]]:
    if isinstance(node, EntityNode):
        yield "skos:prefLabel", _literal(node.label, language)
        yield "skos:definition", _literal(node.definition, language)
        if node.term_type in _NOTATIONS:
            yield "skos:notation", _literal(node.label)
    elif isinstance(node.concept, Concept):
        yield "skos:prefLabel", _literal(node.concept.label, language)
        for alias in node.concept.aliases:
            yield "skos:altLabel", _literal(alias.label, language)
        if node.concept.definition:
            yield "skos:definition", _literal(node.concept.definition, language)


def _relations(
    edge: GraphEdge, terms: dict[str, str], references: dict[str, str]
) -> Iterator[tuple[str, str, str]]:
    subject = terms.get(edge.subject)
    if edge.kind == "mapped":
        yield terms[edge.subject], f"skos:{edge.relation}", references[edge.object]
        return
    obj = terms.get(edge.object)
    if subject is None or obj is None:
        return
    if edge.relation in {"broader", "index-subentry"}:
        yield subject, "skos:broader", obj
        yield obj, "skos:narrower", subject
        if edge.relation == "index-subentry":
            yield subject, "bocr:indexSubentry", obj
    elif edge.relation == "related":
        yield subject, "skos:related", obj
    elif edge.relation == "part-of":
        yield subject, "bocr:partOf", obj


def _reference_iri(target: ReferenceConcept) -> str:
    identifier = target.reference_id
    if _ABSOLUTE_IRI.fullmatch(identifier):
        return f"<{_ascii(identifier)}>"
    scheme = quote(target.scheme.scheme_id, safe="")
    key = quote(identifier, safe="")
    return f"<{_NS}reference:{scheme}:{key}>"


def _ascii(value: str) -> str:
    def escape(match: re.Match[str]) -> str:
        point = ord(match.group())
        return f"\\u{point:04x}" if point <= 0xFFFF else f"\\U{point:08x}"

    return _NON_ASCII.sub(escape, value)


def _literal(value: str, language: str | None = None) -> str:
    quoted = _ascii(json.dumps(value, ensure_ascii=False))
    return f"{quoted}@{language}" if language else quoted
