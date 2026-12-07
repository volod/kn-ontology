"""Lexical forms and unambiguous acronym expansions printed in the book."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.term_candidates import BookTermCandidates, TermCandidate
from kn_ontology.ontology.terms import concept_key, singular_key
from kn_ontology.port import EvidenceSource

_ACRONYM_METHODS = frozenset({"acronym-list", "glossary-parenthetical", "parenthetical-acronym"})
_WORD = re.compile(r"\b\w+\b")


@dataclass(frozen=True, slots=True)
class Form:
    key: str
    singular: bool = False
    expansion: tuple[EvidenceSpan, ...] = ()


class BookTerms:
    def __init__(self, source: EvidenceSource, candidates: BookTermCandidates) -> None:
        self.docs = {doc.doc_id: doc.text for doc in source.docs}
        found: dict[str, dict[str, tuple[EvidenceSpan, ...]]] = {}
        readings = (
            row
            for row in candidates.candidates
            if row.term_type == "acronym" and row.evidence.method in _ACRONYM_METHODS
        )
        for row in sorted(readings, key=_expansion_order):
            expansion = concept_key(" ".join(self.text(span) for span in row.support))
            label = concept_key(row.label)
            if expansion and expansion != label:
                matches = found.setdefault(label, {})
                matches.setdefault(expansion, (row.evidence, *row.support))
        self.expansions = {
            label: next(iter(choices.items()))
            for label, choices in found.items()
            if len(choices) == 1
        }

    def text(self, span: EvidenceSpan) -> str:
        return self.docs[span.doc_id][span.char_start : span.char_end]

    def forms(self, label: str) -> Iterator[Form]:
        key = concept_key(label)
        if not key:
            return
        yield from _forms(key)
        evidence: list[EvidenceSpan] = []

        def expand(match: re.Match[str]) -> str:
            word = match.group()
            if word not in self.expansions:
                return word
            text, spans = self.expansions[word]
            evidence.extend(spans)
            return text

        expanded = _WORD.sub(expand, key)
        if evidence:
            yield from _forms(expanded, tuple(evidence))


def _expansion_order(row: TermCandidate) -> tuple[bool, int, str, int]:
    span = row.evidence
    return span.method != "acronym-list", span.page_number, span.block_key, span.char_start


def _forms(key: str, evidence: tuple[EvidenceSpan, ...] = ()) -> Iterator[Form]:
    yield Form(key, expansion=evidence)
    simple = singular_key(key)
    if simple is not None:
        yield Form(simple, singular=True, expansion=evidence)
