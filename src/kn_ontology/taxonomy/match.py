"""Conservative lexical proposals and context from the book's printed relationships."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Literal

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import (
    BookOntology,
    Concept,
)
from kn_ontology.contracts.taxonomy import MappingKind, TaxonomyMapping, mapping_identity
from kn_ontology.keys import version_digest
from kn_ontology.ontology.book import sorted_evidence
from kn_ontology.ontology.terms import concept_key, singular_key
from kn_ontology.taxonomy.input import ReferenceConcept, Scheme
from kn_ontology.taxonomy.terms import BookTerms, Form

_CONTEXT_BONUS = 0.04
_QUALIFIED_LABEL_SCORE = 0.88
_RELATIONAL: dict[Literal["broader", "related"], tuple[MappingKind, MappingKind]] = {
    "broader": ("broadMatch", "narrowMatch"),
    "related": ("relatedMatch", "relatedMatch"),
}
_RELATIONAL_SCORES = {"broadMatch": 0.72, "narrowMatch": 0.72, "relatedMatch": 0.64}
# The texts a reviewer reads beside the evidence; any change to one requires a new decision.
_SUPPORT = (
    "book_label",
    "reference_label",
    "book_match",
    "reference_match",
    "book_context",
    "reference_context",
)


@dataclass(frozen=True, slots=True)
class _Label:
    text: str
    primary: bool
    evidence: tuple[EvidenceSpan, ...] = ()
    parent: str = ""


@dataclass(frozen=True, slots=True)
class _Match:
    kind: MappingKind
    method: str
    score: float
    book: str
    reference: str
    evidence: tuple[EvidenceSpan, ...] = ()
    book_context: str = ""
    reference_context: str = ""


@dataclass(frozen=True, slots=True)
class _Neighbor:
    concept: Concept
    evidence: tuple[EvidenceSpan, ...]
    kind: MappingKind


def propose_mappings(book: BookOntology, terms: BookTerms, scheme: Scheme) -> list[TaxonomyMapping]:
    reference = _ReferenceLabels(scheme, terms)
    neighbors = _neighbors(book)
    lexical = {
        item.concept_id: reference.matches(terms, item, neighbors[item.concept_id])
        for item in book.concepts
    }
    return [
        _record(item, target, match, terms, scheme)
        for item in book.concepts
        for target, match in sorted(
            (lexical[item.concept_id] or _context_only(neighbors[item.concept_id], lexical)).items()
        )
    ]


class _ReferenceLabels:
    def __init__(self, scheme: Scheme, terms: BookTerms) -> None:
        self.scheme = scheme
        self.index: dict[str, list[tuple[str, _Label, Form]]] = defaultdict(list)
        for target in scheme.concepts.values():
            for label in (*_labels(target), *_qualified_labels(scheme, target)):
                for form in terms.forms(label.text):
                    self.index[form.key].append((target.concept_id, label, form))

    def matches(
        self, terms: BookTerms, concept: Concept, neighbors: list[_Neighbor]
    ) -> dict[str, _Match]:
        offers: list[tuple[str, _Match]] = []
        for label in _labels(concept):
            for form in terms.forms(label.text):
                for target, other, other_form in self.index.get(form.key, ()):
                    match = _lexical(label, form, other, other_form)
                    match = self._with_context(match, target, neighbors, other.parent)
                    if not other.parent or match.book_context:
                        offers.append((target, match))
        return _best(offers)

    def _with_context(
        self, match: _Match, target: str, neighbors: list[_Neighbor], required_parent: str
    ) -> _Match:
        labels = (
            self.scheme.concepts[parent].label for parent in self.scheme.concepts[target].broader
        )
        parents = [
            label
            for label in labels
            if not required_parent or concept_key(label) == required_parent
        ]
        for neighbor in neighbors:
            if neighbor.kind != "broadMatch":
                continue
            context = neighbor.concept.label
            for parent in parents:
                if _base(context) == _base(parent):
                    return replace(
                        match,
                        method=f"{match.method}+broader-context",
                        score=min(1.0, round(match.score + _CONTEXT_BONUS, 2)),
                        evidence=(*match.evidence, *neighbor.evidence),
                        book_context=context,
                        reference_context=parent,
                    )
        return match


def _base(label: str) -> str:
    key = concept_key(label)
    return singular_key(key) or key


def _labels(concept: Concept | ReferenceConcept) -> Iterator[_Label]:
    yield _Label(concept.label, True)
    if isinstance(concept, Concept):
        for alias in concept.aliases:
            yield _Label(alias.label, False, tuple(alias.evidence))
    else:
        for alias_text in concept.aliases:
            yield _Label(alias_text, False)


def _qualified_labels(scheme: Scheme, concept: ReferenceConcept) -> Iterator[_Label]:
    prefix, separator, suffix = concept.label.partition(":")
    parents = {concept_key(scheme.concepts[parent].label) for parent in concept.broader}
    if separator and suffix.strip() and concept_key(prefix) in parents:
        yield _Label(suffix.strip(), False, parent=concept_key(prefix))


def _lexical(left: _Label, form: Form, right: _Label, target_form: Form) -> _Match:
    evidence = (*left.evidence, *form.expansion, *target_form.expansion)
    kind: MappingKind
    if right.parent:
        kind, method, score = "closeMatch", "qualified-label", _QUALIFIED_LABEL_SCORE
    elif form.expansion or target_form.expansion:
        kind, method, score = "closeMatch", "book-acronym", 0.84
    elif not left.primary:
        kind, method, score = "closeMatch", "book-alias", 0.9
    elif not right.primary:
        kind, method, score = "closeMatch", "reference-alias", 0.9
    elif form.singular or target_form.singular:
        kind, method, score = "closeMatch", "singular-label", 0.94
    else:
        kind, method, score = "exactMatch", "preferred-label", 0.96
    return _Match(kind, method, score, left.text, right.text, evidence)


def _neighbors(book: BookOntology) -> dict[str, list[_Neighbor]]:
    concepts = {item.concept_id: item for item in book.concepts}
    result: dict[str, list[_Neighbor]] = {key: [] for key in concepts}
    for item in book.relationships:
        child, parent = concepts[item.subject], concepts[item.object]
        kind = item.kind
        if kind == "index-subentry" and _base(child.label).endswith(" " + _base(parent.label)):
            kind = "broader"
        if kind not in ("broader", "related"):
            continue
        forward, reverse = _RELATIONAL[kind]
        evidence = tuple(item.evidence)
        result[item.subject].append(_Neighbor(parent, evidence, forward))
        result[item.object].append(_Neighbor(child, evidence, reverse))
    return result


def _context_only(
    neighbors: list[_Neighbor], lexical: dict[str, dict[str, _Match]]
) -> dict[str, _Match]:
    offers: list[tuple[str, _Match]] = []
    for neighbor in neighbors:
        for target, match in lexical[neighbor.concept.concept_id].items():
            # Only a directly aligned neighbor can support a contextual proposal.
            offers.append(
                (
                    target,
                    _Match(
                        neighbor.kind,
                        "printed-relationship",
                        _RELATIONAL_SCORES[neighbor.kind],
                        match.book,
                        match.reference,
                        (*neighbor.evidence, *neighbor.concept.evidence, *match.evidence),
                        book_context=neighbor.concept.label,
                    ),
                )
            )
    return _best(offers)


def _best(offers: list[tuple[str, _Match]]) -> dict[str, _Match]:
    result: dict[str, _Match] = {}
    for target, match in sorted(
        offers, key=lambda item: (item[0], item[1].kind != "exactMatch", -item[1].score)
    ):
        result.setdefault(target, match)
    return result


def _record(
    concept: Concept, target: str, match: _Match, terms: BookTerms, scheme: Scheme
) -> TaxonomyMapping:
    spans = sorted_evidence([*concept.evidence, *match.evidence])
    headwords = [span for span in concept.evidence if span.role in ("term", "index-entry")]
    primary = (headwords or concept.evidence)[0]
    evidence = [primary, *(span for span in spans if span != primary)]
    fields: dict[str, object] = {
        "concept_id": concept.concept_id,
        "book_label": concept.label,
        "scheme_id": scheme.metadata.scheme_id,
        "reference_id": target,
        "reference_label": scheme.concepts[target].label,
        "kind": match.kind,
        "method": match.method,
        "score": match.score,
        "book_match": match.book,
        "reference_match": match.reference,
        "book_context": match.book_context,
        "reference_context": match.reference_context,
    }
    # Citations move when a vault is split or renamed. Decisions follow the printed blocks and
    # exact supporting text, and a changed scheme or changed reading requires a new decision.
    support = {
        **{name: fields[name] for name in _SUPPORT},
        "evidence": sorted(
            {(span.block_key, span.role, span.method, terms.text(span)) for span in evidence}
        ),
    }
    record = {**fields, "support_sha256": version_digest(support), "evidence": evidence}
    key = mapping_identity(scheme.metadata, TaxonomyMapping.model_construct(**record)).text
    return TaxonomyMapping.model_validate({**record, "mapping_id": key})
