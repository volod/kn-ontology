"""Extract review candidates from the same evidence used by the ontology."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from kn_ontology.candidates.config import CandidateConfig, Gazetteer
from kn_ontology.candidates.patterns import (
    Reading,
    body_patterns,
    headings,
    infer_type,
    is_term,
    list_entries,
)
from kn_ontology.contracts.evidence import EvidenceRole, EvidenceSpan
from kn_ontology.contracts.term_candidates import (
    BookTermCandidates,
    TermCandidate,
    TermType,
)
from kn_ontology.ontology.book import sorted_evidence
from kn_ontology.ontology.claims import Claims, Span, trimmed
from kn_ontology.ontology.documents import SourceDoc
from kn_ontology.ontology.terms import is_label
from kn_ontology.port import EvidenceSource

# Experimental hook. The proposer returns block-relative offsets and supplies no labels or types.
Proposer = Callable[[str], Iterable[tuple[int, int]]]
_NAMED_TYPES = frozenset({"organization", "mission", "spacecraft", "system", "standard"})
_APPARATUS = frozenset({"index", "glossary"})


@dataclass(slots=True)
class _Occurrence:
    label: str
    evidence: EvidenceSpan
    term_type: TermType
    support: list[EvidenceSpan] = field(default_factory=list)

    def record(self) -> TermCandidate:
        return TermCandidate(
            label=self.label,
            evidence=self.evidence,
            term_type=self.term_type,
            support=sorted_evidence(self.support),
        )


def collect_candidates(
    source: EvidenceSource,
    config: CandidateConfig,
    claims: Claims,
    *,
    proposer: Proposer | None = None,
) -> BookTermCandidates:
    """Collect exact, unmarked occurrences of ``source`` and its apparatus ``claims``.

    This never changes the accepted claims.
    """
    gazetteer = Gazetteer(config.gazetteer)
    found: dict[tuple[str, int, int, TermType, str], _Occurrence] = {}
    enabled = set(config.enabled_types)
    for reading in _apparatus(claims):
        _add(found, reading, enabled)
        for match in _reference_matches(reading.span, gazetteer):
            _add(found, match, enabled)
    for doc in source.docs:
        for reading in _document(doc, gazetteer, proposer):
            _add(found, reading, enabled)
    return BookTermCandidates(
        source_sha256=source.source_sha256,
        enabled_types=sorted(enabled),
        candidates=[row.record() for row in sorted(found.values(), key=_order)],
    )


def _add(
    found: dict[tuple[str, int, int, TermType, str], _Occurrence],
    reading: Reading,
    enabled: set[TermType],
) -> None:
    if reading.term_type not in enabled:
        return
    span, method, kind = reading.span, reading.method, reading.term_type
    if span.doc.borders_marker(span.start, span.end):
        return
    rows = span.doc.resolved(span.start, span.end, reading.role, method)
    if len(rows) != 1:
        return
    row = rows[0]
    if row.char_start != span.start or row.char_end != span.end:
        return
    key = (span.doc.doc_id, span.start, span.end, kind, method)
    item = found.get(key)
    if item is None:
        item = _Occurrence(span.text, row, kind)
        found[key] = item
    if reading.support is not None:
        support = reading.support
        item.support.extend(
            support.doc.resolved(support.start, support.end, reading.support_role, method)
        )


def _order(item: _Occurrence) -> tuple[str, int, str, int, int, str]:
    span = item.evidence
    return (
        item.term_type,
        span.page_number,
        span.doc_id,
        span.char_start,
        span.char_end,
        span.method,
    )


def _apparatus(claims: Claims) -> Iterator[Reading]:
    for claim in claims.terms:
        role: EvidenceRole = "index-entry" if claim.source == "index" else "term"
        yield Reading(
            claim.label, infer_type(claim.label.text), claim.method, role, claim.definition
        )
    for alias in claims.aliases:
        if is_term(alias.alias.text):
            yield Reading(
                alias.alias,
                infer_type(alias.alias.text),
                alias.method,
                "alias",
                alias.owner,
                "term",
            )
        if is_term(alias.owner.text):
            yield Reading(alias.owner, infer_type(alias.owner.text), alias.method)
    yield from _cross_references(claims)


def _cross_references(claims: Claims) -> Iterator[Reading]:
    for relation in claims.relations:
        is_subentry = relation.kind == "index-subentry"
        role: EvidenceRole = "index-entry" if is_subentry else "cross-reference"
        spans = (relation.subject,) if is_subentry else (relation.subject, relation.obj)
        for span in spans:
            if is_term(span.text):
                yield Reading(span, infer_type(span.text), relation.method, role)


def _document(doc: SourceDoc, gazetteer: Gazetteer, proposer: Proposer | None) -> Iterator[Reading]:
    if doc.role in _APPARATUS:
        return
    for fragment in doc.fragments:
        if fragment.tainted:
            continue
        block = Span(doc, fragment.char_start, fragment.char_end)
        if doc.role != "body":
            yield from list_entries(block)
        else:
            yield from headings(block)
            yield from body_patterns(block)
        for line in _resolved_parts(block):
            yield from _reference_matches(line, gazetteer)
            if proposer is not None and doc.role == "body":
                yield from _proposed(line, proposer)


def _resolved_parts(block: Span) -> Iterator[Span]:
    """Give the gazetteer and optional proposer only text between markers."""
    for start, end in block.doc.unmarked(block.start, block.end):
        if start < end:
            yield Span(block.doc, start, end)


def _reference_matches(span: Span, gazetteer: Gazetteer) -> Iterator[Reading]:
    for label, kind in gazetteer.matches(span):
        yield Reading(label, kind, "gazetteer")


def _proposed(span: Span, proposer: Proposer) -> Iterator[Reading]:
    for start, end in proposer(span.text):
        if not 0 <= start < end <= span.end - span.start:
            continue
        label = trimmed(span.doc, span.start + start, span.start + end)
        if _inside_word(label):
            continue
        kind = infer_type(label.text)
        if kind in _NAMED_TYPES and is_label(label.text):
            yield Reading(label, kind, "proposer")


def _inside_word(span: Span) -> bool:
    text = span.doc.text
    return text[span.start - 1 : span.start].isalnum() or text[span.end : span.end + 1].isalnum()
