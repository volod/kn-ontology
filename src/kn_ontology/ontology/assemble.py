"""Decide which claims the book's evidence supports, in a fixed order.

1. Glossary headwords become concepts; a headword defined twice keeps one concept per sense.
2. Index headings join the glossary concept of the same key, or the one a glossary alias names,
   or become index concepts of their own.
3. Aliases are accepted when their owner is one concept and no other concept claims the name.
4. Relationships are accepted when both ends are one concept each. Body statements are read
   last, against the finished lexicon.

A claim with an unresolved reading in its span, an ambiguous end, or an end the book never
defines is a proposal. Output order is a function of the claims alone.
"""

from kn_ontology.contracts.ontology import (
    BookOntology,
    Concept,
    Relationship,
)
from kn_ontology.ontology.aliases import accept_aliases, glossary_alias_owners
from kn_ontology.ontology.book import Book
from kn_ontology.ontology.claims import Claims, TermClaim
from kn_ontology.ontology.relations import accept_relations
from kn_ontology.ontology.statements import Prefix, statement_claims
from kn_ontology.ontology.terms import (
    MAX_LABEL_WORDS,
    concept_key,
    phrase_key,
    singular_key,
)
from kn_ontology.port import EvidenceSource

_BREAKS = " ,;:("


def assemble_ontology(source: EvidenceSource, claims: Claims) -> BookOntology:
    """The ontology the source's printed apparatus ``claims`` and its running text support."""
    book = Book(source.source_sha256)
    _glossary_terms(book, [claim for claim in claims.terms if claim.source == "glossary"])
    _index_terms(book, [claim for claim in claims.terms if claim.source == "index"], claims)
    accept_aliases(book, claims.aliases)
    body = Claims()
    for doc in source.docs:
        if doc.role not in ("glossary", "index"):
            body.extend(statement_claims(doc, _prefix(book), lambda text: bool(book.resolve(text))))
    accept_aliases(book, body.aliases)
    relations = accept_relations(book, [*claims.relations, *body.relations])
    return _record(book, relations)


def _glossary_terms(book: Book, terms: list[TermClaim]) -> None:
    grouped: dict[str, list[TermClaim]] = {}
    for claim in terms:
        if claim.label.tainted:
            book.propose(
                "concept",
                "unresolved-text",
                claim.method,
                claim.label.readable,
                claim.label.evidence("term", claim.method),
            )
        else:
            grouped.setdefault(concept_key(claim.label.text), []).append(claim)
    for group in grouped.values():
        _senses(book, group)


def _senses(book: Book, group: list[TermClaim]) -> None:
    """One concept per distinct definition of a headword; a repeated one joins its twin."""
    senses = _distinct(group)
    for number, claim in enumerate(senses, start=1):
        draft = book.add(claim, number if len(senses) > 1 else None)
        _definition(book, draft.concept_id, claim)
    for claim in group:
        # Later aliases and relations identify their originating claim by object identity.
        if id(claim) not in book.of_claim:
            twin = next(item for item in senses if _same(item, claim))
            book.attach(book.drafts[book.of_claim[id(twin)]], claim)


def _distinct(group: list[TermClaim]) -> list[TermClaim]:
    kept: list[TermClaim] = []
    for claim in group:
        if not any(_same(item, claim) for item in kept):
            kept.append(claim)
    return kept


def _same(left: TermClaim, right: TermClaim) -> bool:
    if left.definition is None or right.definition is None:
        return left.definition is right.definition
    return " ".join(left.definition.text.split()) == " ".join(right.definition.text.split())


def _definition(book: Book, cid: str, claim: TermClaim) -> None:
    definition = claim.definition
    if definition is None:
        return
    rows = definition.evidence("definition", claim.method)
    if definition.tainted:
        book.propose(
            "definition",
            "unresolved-text",
            claim.method,
            definition.readable,
            rows,
            candidates=[cid],
        )
        return
    draft = book.drafts[cid]
    draft.definition = definition.text
    draft.evidence.extend(rows)


def _index_terms(book: Book, terms: list[TermClaim], claims: Claims) -> None:
    owners = glossary_alias_owners(book, claims.aliases)
    for claim in terms:
        if claim.label.tainted:
            book.propose(
                "concept",
                "unresolved-text",
                claim.method,
                claim.label.readable,
                claim.label.evidence("index-entry", claim.method),
            )
            continue
        key = concept_key(claim.label.text)
        found = book.by_key.get(key) or ([owners[key]] if key in owners else [])
        if len(found) > 1:
            book.propose(
                "concept",
                "ambiguous-term",
                claim.method,
                claim.label.readable,
                claim.label.evidence("index-entry", claim.method),
                candidates=found,
            )
        elif found:
            book.attach(book.drafts[found[0]], claim)
        else:
            book.add(claim, None)


def _prefix(book: Book) -> Prefix:
    keys = book.keys()

    def prefix(text: str) -> int:
        for end in reversed(_word_ends(text)):
            key = phrase_key(text[:end])
            if key in keys or singular_key(key) in keys:
                return end
        return 0

    return prefix


def _word_ends(text: str) -> list[int]:
    ends: list[int] = []
    words = 0
    for index, char in enumerate(text):
        if (index + 1 == len(text) or text[index + 1] in _BREAKS) and char not in _BREAKS:
            ends.append(index + 1)
            words += 1
            if words >= MAX_LABEL_WORDS:
                break
    return ends


def _record(book: Book, relations: list[Relationship]) -> BookOntology:
    concepts = sorted((draft.concept() for draft in book.drafts.values()), key=_concept_order)
    proposals = sorted(
        book.proposals.values(), key=lambda row: (row.kind, row.reason, row.label, row.proposal_id)
    )
    return BookOntology(
        source_sha256=book.source,
        concepts=concepts,
        relationships=relations,
        proposals=proposals,
    )


def _concept_order(concept: Concept) -> tuple[str, int]:
    return (concept.key, concept.sense or 0)
