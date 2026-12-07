"""Load local, checksum-pinned reference schemes from Turtle or the CSV profile."""

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import yaml
from pydantic import Field
from rdflib import OWL, RDF, SKOS, Graph, Literal, URIRef
from rdflib.exceptions import ParserError

from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.taxonomy import SHA256_PATTERN, ReferenceScheme
from kn_ontology.contracts.vocabulary import (
    SKOS_VERIFICATION_PREDICATE,
    VERIFICATION_STATES,
    VerificationState,
)

_HEADER = ["id", "pref_label", "alt_labels", "broader"]


class SchemeInput(StrictRow):
    """Settings in a manifest, with the file path relative to that manifest."""

    scheme_id: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    edition: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)
    file: str = Field(min_length=1)
    verification: VerificationState | None = None

    def path(self, base: Path) -> Path:
        return base / self.file


@dataclass(frozen=True, slots=True)
class ReferenceConcept:
    concept_id: str
    label: str
    aliases: tuple[str, ...]
    broader: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Scheme:
    metadata: ReferenceScheme
    concepts: dict[str, ReferenceConcept]


def read_scheme_input(manifest: Path) -> SchemeInput:
    try:
        return SchemeInput.model_validate(yaml.safe_load(manifest.read_text(encoding="utf-8")))
    except (ValueError, yaml.YAMLError) as exc:
        raise ValueError(f"invalid taxonomy manifest {manifest}: {exc}") from exc


def load_scheme(spec: SchemeInput, base: Path) -> Scheme:
    path = spec.path(base)
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != spec.sha256:
        raise ValueError(f"taxonomy checksum mismatch: {path}")
    verification = spec.verification
    if path.suffix.lower() == ".ttl":
        concepts, verification = _turtle(payload, spec)
    elif path.suffix.lower() == ".csv":
        concepts = _table(payload)
    else:
        raise ValueError(f"expected a .ttl or .csv taxonomy: {path}")
    if not concepts:
        raise ValueError(f"taxonomy scheme {spec.scheme_id} has no active labelled concepts")
    return Scheme(
        ReferenceScheme(
            scheme_id=spec.scheme_id,
            publisher=spec.publisher,
            edition=spec.edition,
            sha256=spec.sha256,
            verification=verification or "unverified",
        ),
        concepts,
    )


def _turtle(
    payload: bytes, spec: SchemeInput
) -> tuple[dict[str, ReferenceConcept], VerificationState | None]:
    try:
        graph = Graph().parse(
            data=payload, format="turtle", publicID="https://book-ocr.invalid/taxonomy/"
        )
    except (ParserError, SyntaxError, UnicodeError) as exc:
        raise ValueError("invalid SKOS Turtle taxonomy") from exc
    if not urlsplit(spec.scheme_id).scheme:
        raise ValueError("a Turtle taxonomy scheme_id must be its absolute scheme IRI")
    scheme = URIRef(spec.scheme_id)
    if (scheme, RDF.type, SKOS.ConceptScheme) not in graph:
        raise ValueError(f"SKOS ConceptScheme not found: {spec.scheme_id}")
    membership = set(graph.subjects(SKOS.inScheme, scheme))
    membership.update(graph.subjects(SKOS.topConceptOf, scheme))
    membership.update(graph.objects(scheme, SKOS.hasTopConcept))
    members = {
        node
        for node in membership
        if isinstance(node, URIRef)
        and (node, RDF.type, SKOS.Concept) in graph
        and Literal(True) not in graph.objects(node, OWL.deprecated)
    }
    concepts: dict[str, ReferenceConcept] = {}
    for node in sorted(members):
        preferred = _labels(graph, node, SKOS.prefLabel)
        if not preferred:
            raise ValueError(f"SKOS concept has no preferred label: {node}")
        aliases = sorted(set(preferred[1:] + _labels(graph, node, SKOS.altLabel)) - {preferred[0]})
        parents = set(graph.objects(node, SKOS.broader)) | set(graph.subjects(SKOS.narrower, node))
        concepts[str(node)] = ReferenceConcept(
            str(node),
            preferred[0],
            tuple(aliases),
            tuple(sorted(map(str, (parents & members) - {node}))),
        )
    return concepts, _verification(graph, scheme, spec.verification)


def _labels(graph: Graph, node: URIRef, predicate: URIRef) -> list[str]:
    labels = [
        term
        for term in graph.objects(node, predicate)
        if isinstance(term, Literal) and term.strip()
    ]
    return [str(term) for term in sorted(labels, key=_label_order)]


def _label_order(label: Literal) -> tuple[int, str, str]:
    language = (label.language or "").lower()
    rank = 0 if language.split("-")[0] == "en" else 2 if language else 1
    return rank, language, str(label)


def _verification(
    graph: Graph, scheme: URIRef, supplied: VerificationState | None
) -> VerificationState | None:
    states = {str(value) for value in graph.objects(scheme, SKOS_VERIFICATION_PREDICATE)}
    if not states:
        return supplied
    if len(states) != 1:
        raise ValueError("conflicting SKOS verification states")
    state = next(iter(states))
    if state not in VERIFICATION_STATES:
        raise ValueError("unknown SKOS verification state")
    if supplied is not None and supplied != state:
        raise ValueError("manifest verification conflicts with SKOS verification")
    return cast(VerificationState, state)


def _table(payload: bytes) -> dict[str, ReferenceConcept]:
    records: dict[str, ReferenceConcept] = {}
    try:
        rows = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        if next(rows, None) != _HEADER:
            raise ValueError("taxonomy CSV header must be id,pref_label,alt_labels,broader")
        for row in rows:
            if len(row) != len(_HEADER):
                raise ValueError(f"taxonomy CSV row {rows.line_num} must have four columns")
            key, label, aliases, parents = (cell.strip() for cell in row)
            if not key or not label or key in records:
                raise ValueError(
                    f"missing or duplicate taxonomy concept at CSV row {rows.line_num}"
                )
            records[key] = ReferenceConcept(key, label, _items(aliases), _items(parents))
    except csv.Error as exc:
        raise ValueError("invalid taxonomy CSV") from exc
    for concept in records.values():
        if concept.concept_id in concept.broader or set(concept.broader) - records.keys():
            raise ValueError(f"invalid broader IDs for taxonomy concept {concept.concept_id}")
    return records


def _items(value: str) -> tuple[str, ...]:
    return tuple(sorted({item.strip() for item in value.split("|") if item.strip()}))
