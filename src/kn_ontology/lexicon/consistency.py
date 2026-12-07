"""Compare printed acronym expansions and units for explicitly defined symbols."""

import re
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from kn_ontology.candidates.patterns import definition_units, list_entries
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.term_candidates import BookTermCandidates, TermCandidate
from kn_ontology.lexicon.evidence import FlagReason, LexiconFlag, RecognitionText
from kn_ontology.ontology.claims import Span
from kn_ontology.ontology.terms import concept_key

_ACRONYM_APPARATUS = frozenset({"acronym-list", "glossary-parenthetical"})
_BODY_ACRONYM = "parenthetical-acronym"
_SYMBOL_LIST = "symbol-list"
_BODY_SYMBOL = "where-definition"
_LAYOUT_UNITS = str.maketrans({"\u00b2": "2", "\u00b3": "3", "\u2212": "-", "\u2032": "'"})


@dataclass(frozen=True, slots=True)
class Reading:
    label: str
    value: str
    evidence: list[EvidenceSpan]


def consistency_flags(
    text: RecognitionText, candidates: BookTermCandidates
) -> Iterator[LexiconFlag]:
    yield from _acronym_flags(text, candidates)
    yield from _symbol_flags(text, candidates)


def _acronym_flags(text: RecognitionText, candidates: BookTermCandidates) -> Iterator[LexiconFlag]:
    acronyms: dict[str, list[Reading]] = defaultdict(list)
    uses: dict[str, list[Reading]] = defaultdict(list)
    for row in candidates.candidates:
        if row.term_type != "acronym" or not row.support:
            continue
        value = " ".join(text.text(span) for span in row.support)
        reading = Reading(row.label, value, [row.evidence, *row.support])
        if row.evidence.method in _ACRONYM_APPARATUS:
            acronyms[row.label].append(reading)
        elif row.evidence.method == _BODY_ACRONYM:
            uses[row.label].append(reading)
    for label in sorted(acronyms.keys() | uses.keys()):
        yield from _compare(text, "acronym-expansion", acronyms[label], uses[label], concept_key)


def _symbol_flags(text: RecognitionText, candidates: BookTermCandidates) -> Iterator[LexiconFlag]:
    symbols: dict[str, list[Reading]] = defaultdict(list)
    for row in candidates.candidates:
        if row.term_type == "symbol" and row.evidence.method == _SYMBOL_LIST and row.support:
            symbols[_notation(row.label)].extend(_list_units(text, row))
    for row in candidates.candidates:
        if row.term_type != "parameter" or row.evidence.method != _BODY_SYMBOL:
            continue
        expected = symbols.get(_notation(row.label))
        if expected:
            yield from _compare(text, "symbol-unit", expected, list(_where_units(text, row)), _unit)


def _compare(
    text: RecognitionText,
    reason: FlagReason,
    preferred: list[Reading],
    used: list[Reading],
    key: Callable[[str], str],
) -> Iterator[LexiconFlag]:
    baseline = preferred or used[:1]
    if not baseline:
        return
    seen = {key(reading.value) for reading in baseline}
    for reading in used if preferred else used[1:]:
        if key(reading.value) not in seen:
            original = baseline[0]
            yield text.flag(
                reason,
                f"{reading.label}: {reading.value}",
                f"{original.label}: {original.value}",
                [*reading.evidence, *original.evidence],
            )
    if len(seen) > 1 and reason == "acronym-expansion":
        original = baseline[0]
        for reading in baseline[1:]:
            if key(reading.value) != key(original.value):
                yield text.flag(
                    reason,
                    f"{reading.label}: {reading.value}",
                    f"{original.label}: {original.value}",
                    [*reading.evidence, *original.evidence],
                )


def _list_units(text: RecognitionText, row: TermCandidate) -> Iterator[Reading]:
    doc = text.docs[row.evidence.doc_id]
    start = doc.text.rfind("\n", 0, row.evidence.char_start) + 1
    end = doc.text.find("\n", row.evidence.char_end)
    line = Span(doc, start, len(doc.text) if end < 0 else end)
    for reading in list_entries(line):
        if reading.term_type == "unit":
            unit = _unit_reading(row, reading.span)
            if unit is not None:
                yield unit


def _where_units(text: RecognitionText, row: TermCandidate) -> Iterator[Reading]:
    doc = text.docs[row.evidence.doc_id]
    end = row.evidence.char_end
    # Keep the definition on the same line, block, and sentence as the printed symbol.
    fragment = next(part for part in doc.fragments if part.char_start <= end - 1 < part.char_end)
    limit = fragment.char_end
    context = doc.text[end:limit]
    stop = re.search(r"\n|[.!?](?!\d)", context)
    if stop is not None:
        limit = end + stop.start()
    for span in definition_units(Span(doc, end, limit)):
        unit = _unit_reading(row, span)
        if unit is not None:
            yield unit


def _unit_reading(row: TermCandidate, unit: Span) -> Reading | None:
    evidence = unit.doc.resolved(unit.start, unit.end, "definition", "recognition-cross-check")
    return Reading(row.label, unit.text, [*evidence, row.evidence]) if evidence else None


def _notation(value: str) -> str:
    return value.translate(_LAYOUT_UNITS).replace("_{", "_").replace("}", "")


def _unit(value: str) -> str:
    return _notation(value).replace("^", "")
