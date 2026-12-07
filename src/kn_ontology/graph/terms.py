"""Printed definitions and unambiguous mentions for the knowledge graph."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterator

from kn_ontology.candidates.config import Gazetteer
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.graph import EntityNode, GraphEdge
from kn_ontology.contracts.ontology import Concept
from kn_ontology.contracts.term_candidates import BookTermCandidates, TermType
from kn_ontology.ontology.book import sorted_evidence
from kn_ontology.ontology.claims import Span
from kn_ontology.ontology.documents import SourceDoc
from kn_ontology.ontology.terms import concept_key
from kn_ontology.port import EvidenceSource

_DEFINITION_METHODS = frozenset({"acronym-list", "symbol-list", "parenthetical-acronym"})


def graph_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256(json.dumps(parts).encode("ascii")).hexdigest()
    return f"{prefix}:{digest}"


def entity_nodes(source: EvidenceSource, candidates: BookTermCandidates) -> Iterator[EntityNode]:
    docs = {doc.doc_id: doc for doc in source.docs}
    definitions: dict[tuple[TermType, str, str], list[EvidenceSpan]] = defaultdict(list)
    for item in candidates.candidates:
        if item.support and item.evidence.method in _DEFINITION_METHODS:
            first, last = item.support[0], item.support[-1]
            definition = docs[first.doc_id].text[first.char_start : last.char_end]
            definitions[item.term_type, item.label, definition].extend(
                [item.evidence, *item.support]
            )
    for (kind, label, definition), evidence in definitions.items():
        yield EntityNode(
            node_id=graph_id("entity", source.source_sha256, kind, label, definition),
            term_type=kind,
            label=label,
            definition=definition,
            evidence=sorted_evidence(evidence),
        )


def mention_edges(
    source: EvidenceSource, concepts: list[Concept], sections: dict[str, str]
) -> Iterator[GraphEdge]:
    """Link exact printed uses of a label or alias with one possible owner."""
    owners: dict[str, set[str]] = defaultdict(set)
    for concept in concepts:
        for label in (concept.label, *(alias.label for alias in concept.aliases)):
            owners[concept_key(label)].add(concept.concept_id)
    unique = {key: next(iter(ids)) for key, ids in owners.items() if len(ids) == 1}
    gazetteer = Gazetteer(dict.fromkeys(unique, "concept"))
    mentions: dict[tuple[str, str], list[EvidenceSpan]] = defaultdict(list)
    for doc in source.docs:
        if doc.role == "body":
            for span, key in _label_spans(doc, gazetteer):
                mentions[sections[doc.doc_id], unique[key]].append(span)
    for (section, concept_id), evidence in mentions.items():
        yield GraphEdge(
            kind="mention",
            relation="mentions",
            subject=section,
            object=concept_id,
            evidence=sorted_evidence(evidence),
        )


def _label_spans(doc: SourceDoc, gazetteer: Gazetteer) -> Iterator[tuple[EvidenceSpan, str]]:
    for fragment in doc.fragments:
        if fragment.tainted:
            continue
        block = Span(doc, fragment.char_start, fragment.char_end)
        for hit, _ in gazetteer.matches(block):
            if not doc.borders_marker(hit.start, hit.end):
                for span in doc.resolved(hit.start, hit.end, "term", "book-label"):
                    yield span, concept_key(hit.text)


def entity_edges(nodes: list[EntityNode], sections: dict[str, str]) -> Iterator[GraphEdge]:
    for node in nodes:
        by_section: dict[str, list[EvidenceSpan]] = defaultdict(list)
        for span in node.evidence:
            if span.role == "term":
                by_section[sections[span.doc_id]].append(span)
        for section, evidence in by_section.items():
            yield GraphEdge(
                kind="mention",
                relation="mentions",
                subject=section,
                object=node.node_id,
                evidence=evidence,
            )
