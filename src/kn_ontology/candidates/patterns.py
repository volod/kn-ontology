"""Deterministic readers for headings, nomenclature, and printed definition patterns."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from kn_ontology.contracts.evidence import EvidenceRole
from kn_ontology.contracts.term_candidates import TermType
from kn_ontology.ontology.claims import Span, trimmed
from kn_ontology.ontology.terms import concept_key, is_label

_WORD = r"[^\W\d_][^\W_]*(?:[-\u2010-\u2013'][^\W_]+)*"
_PHRASE = rf"{_WORD}(?:[ \t]+{_WORD}){{0,7}}"
_ACRONYM = r"[A-Z][A-Z0-9&-]{1,9}"
_GREEK = r"\\(?:alpha|beta|gamma|delta|epsilon|theta|lambda|mu|nu|pi|rho|sigma|tau|phi|omega)"
_SYMBOL = rf"(?:[^\W\d_]|{_GREEK})(?:_(?:\{{\w+\}}|\w+)|\d+)?['\u2032]?"
_UNIT_ATOM = (
    r"(?:km|cm|mm|m|ms|s|min|h|kg|g|mg|N|kN|Pa|kPa|MPa|rad|deg|K|Hz|kHz|MHz|W|kW|V|A|J|kJ|mol|L)"
)
_UNIT_PART = rf"{_UNIT_ATOM}(?:\^?-?\d+|[\u00b2\u00b3])?"
_UNIT = rf"(?:{_UNIT_PART}(?:[/\u00b7]{_UNIT_PART})*|%|\u00b0[CF]?)"
_UNIT_NAMES = {
    "m": r"met(?:er|re)s?",
    "s": r"seconds?",
    "h": r"hours?",
    "g": r"grams?",
    "N": r"newtons?",
    "K": r"kelvins?",
    "A": r"amp(?:ere)?s?",
    "V": r"volts?",
    "W": r"watts?",
    "J": r"joules?",
    "L": r"lit(?:er|re)s?",
}
_MEASURE = re.compile(rf"(?<![\w.])[+-]?\d+(?:\.\d+)?[ \t]*(?P<label>{_UNIT})(?![\w/])")
_BRACKETED_UNIT = re.compile(rf"\((?P<paren>{_UNIT})\)|\[(?P<bracket>{_UNIT})\]")
_STANDARD = r"(?:ISO(?:/IEC)?|IEC|IEEE|ANSI|ASTM|ECSS|RFC)[ -][A-Z]?\d[\w:./-]*"
_STANDARD_MENTION = re.compile(rf"(?<!\w)(?P<label>{_STANDARD})(?!\w)")
_ORGANIZATION = r"Agency|Administration|Institute|Bureau|University|Corporation|Consortium"
_MISSION = r"Mission|Expedition"
_SPACECRAFT = r"Spacecraft|Orbiter|Lander|Rover|Probe"
_SYSTEM = r"System|Subsystem"
_ENTITY_SUFFIX = rf"{_ORGANIZATION}|{_MISSION}|{_SPACECRAFT}|{_SYSTEM}"
_CAP_WORD = r"[A-Z][\w]*(?:[-'][\w]+)*"
_NAME_CONNECTOR = r"(?:and|of|for|the|&)[ \t]+"
_ENTITY = re.compile(
    rf"\b(?P<label>(?!(?:The|An?|This|That)\b){_CAP_WORD}"
    rf"(?:[ \t]+(?:{_NAME_CONNECTOR})?{_CAP_WORD}){{0,4}}"
    rf"[ \t]+(?:{_NAME_CONNECTOR})?(?:{_ENTITY_SUFFIX}))\b"
)
_INTRO = re.compile(rf"\((?P<label>{_ACRONYM})\)(?!\w)")
_DEFINED = re.compile(
    rf"(?:^|(?<=[.!?])[ \t]+)(?:(?i:the|a|an)[ \t]+)?(?P<label>{_PHRASE})"
    r"[ \t]+(?i:is[ \t]+defined[ \t]+as)\b"
)
_QUOTED_DEFINED = re.compile(
    rf'["\u201c](?P<label>{_PHRASE})["\u201d][ \t]+(?i:is[ \t]+defined[ \t]+as)\b'
)
_WHERE = re.compile(
    rf"(?i:\bwhere)[ \t]+(?:\$(?P<math>{_SYMBOL})\$|(?P<label>{_SYMBOL}))"
    r"[ \t]+(?i:is|denotes|represents)\b"
)
_HEADING = re.compile(
    r"[ \t]{0,3}#{1,6}[ \t]+"
    r"(?:(?:Chapter[ \t]+[ivxlcdm]+|(?:Chapter[ \t]+)?\d+(?:[.-]\d+)*)[.):]?[ \t]+)?",
    re.I,
)
_LIST_ENTRY = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?P<label>[^|:\t]+?)"
    r"(?:[ \t]*:[ \t]*|[ \t]+(?:--?|[\u2013\u2014])[ \t]+|\t+| {2,})(?P<body>\S.*)$"
)
_TABLE_ENTRY = re.compile(
    r"^[ \t]*\|[ \t]*(?P<label>[^|]+?)\s*\|\s*(?P<body>[^|]+?)\s*\|"
    rf"(?:[ \t]*(?P<unit>{_UNIT})[ \t]*\|)?"
)
_CONNECTOR = re.compile(r"(?i)^(?:the|a|an|of|for|in|to|on|or|and|with|by)$")
_LINE = re.compile(r"[^\n]+")


@dataclass(frozen=True, slots=True)
class Reading:
    span: Span
    term_type: TermType
    method: str
    role: EvidenceRole = "term"
    support: Span | None = None
    support_role: EvidenceRole = "definition"


def infer_type(text: str) -> TermType:
    """Infer a type only from the printed form of an apparatus label."""
    if re.fullmatch(_STANDARD, text):
        return "standard"
    if re.fullmatch(_UNIT, text):
        return "unit"
    if re.fullmatch(_ACRONYM, text):
        return "acronym"
    words = text.rsplit(maxsplit=1)
    last = words[-1] if len(words) == 2 else ""
    for pattern, kind in _SUFFIX_TYPES:
        if re.fullmatch(pattern, last, re.I):
            return kind
    return "concept"


_SUFFIX_TYPES: tuple[tuple[str, TermType], ...] = (
    (_ORGANIZATION, "organization"),
    (_MISSION, "mission"),
    (_SPACECRAFT, "spacecraft"),
    (_SYSTEM, "system"),
)


def headings(block: Span) -> Iterator[Reading]:
    match = _HEADING.match(block.text)
    if match is not None:
        label = trimmed(block.doc, block.start + match.end(), block.end)
        if is_label(label.text):
            yield Reading(label, infer_type(label.text), "heading")


def list_entries(block: Span) -> Iterator[Reading]:
    """Colon, dash, column spacing, or Markdown table cells."""
    for line_match in _LINE.finditer(block.text):
        yield from _list_entry(_group(block, line_match))


def _list_entry(line: Span) -> Iterator[Reading]:
    table = _TABLE_ENTRY.match(line.text)
    match = table or _LIST_ENTRY.match(line.text)
    if match is None:
        return
    label = _group(line, match, "label")
    definition = _group(line, match, "body")
    math = label.text.startswith("$") and label.text.endswith("$") and len(label.text) > 2
    if math:
        label = trimmed(label.doc, label.start + 1, label.end - 1)
    kind = _list_type(label, definition, math=math)
    if kind is None:
        return
    method = "acronym-list" if kind == "acronym" else "symbol-list"
    yield Reading(label, kind, method, support=definition)
    if kind == "acronym":
        if is_label(definition.text):
            yield Reading(definition, infer_type(definition.text), method)
        return
    yield from _list_units(definition)
    if table is not None and table["unit"] is not None:
        yield Reading(_group(line, table, "unit"), "unit", method)


def definition_units(definition: Span) -> Iterator[Span]:
    """Explicit measured or bracketed units in a printed definition."""
    for match in _MEASURE.finditer(definition.text):
        yield _group(definition, match, "label")
    for match in _BRACKETED_UNIT.finditer(definition.text):
        group = "paren" if match["paren"] is not None else "bracket"
        yield _group(definition, match, group)


def _list_units(definition: Span) -> Iterator[Reading]:
    for unit in definition_units(definition):
        yield Reading(unit, "unit", "symbol-list")


def _list_type(label: Span, definition: Span, *, math: bool) -> TermType | None:
    text = label.text
    if not is_label(definition.text) and not re.search(r"[^\W\d_]", definition.text):
        return None
    if not math and label.doc.role != "symbols" and re.fullmatch(_ACRONYM, text):
        return "acronym"
    if label.doc.role == "acronyms":
        return None
    name = _UNIT_NAMES.get(text)
    if re.fullmatch(_UNIT, text) and (
        name is None or re.match(rf"(?:{name})\b", definition.text, re.I)
    ):
        return "unit"
    if re.fullmatch(_SYMBOL, text):
        return "symbol"
    return None


def _matches(
    block: Span, pattern: re.Pattern[str], kind: TermType, method: str
) -> Iterator[Reading]:
    for match in pattern.finditer(block.text):
        yield Reading(_group(block, match, "label"), kind, method)


def body_patterns(block: Span) -> Iterator[Reading]:
    text = block.text
    yield from _matches(block, _MEASURE, "unit", "printed-measure")
    for match in _STANDARD_MENTION.finditer(text):
        label = _group(block, match, "label", edge=" \t\r\n.,;")
        yield Reading(label, "standard", "standard-identifier")
    for match in _ENTITY.finditer(text):
        label = _group(block, match, "label")
        yield Reading(label, infer_type(label.text), "named-entity-pattern")
    for pattern in (_DEFINED, _QUOTED_DEFINED):
        yield from _matches(block, pattern, "concept", "defined-as")
    for match in _WHERE.finditer(text):
        group = "math" if match["math"] else "label"
        yield Reading(_group(block, match, group), "parameter", "where-definition")
    for match in _INTRO.finditer(text):
        acronym = _group(block, match, "label")
        expansion = _expansion(block, match.start(), acronym.text)
        if expansion is not None:
            yield Reading(acronym, "acronym", "parenthetical-acronym", support=expansion)
            yield Reading(expansion, infer_type(expansion.text), "parenthetical-acronym")


def _expansion(block: Span, stop: int, acronym: str) -> Span | None:
    """Read initials from the contiguous suffix before the parentheses."""
    text = block.text[:stop]
    letters = re.sub(r"[^A-Z0-9]", "", acronym)
    match = re.search(rf"(?<![\w'-]){_PHRASE}[ \t]+$", text)
    if match is None:
        return None
    words = list(re.finditer(_WORD, match.group()))
    for word in reversed(words):
        expansion = text[match.start() + word.start() :].rstrip()
        if _CONNECTOR.fullmatch(word.group()):
            continue
        initials = "".join(
            part[0].upper()
            for part in re.findall(_WORD, expansion)
            if not _CONNECTOR.fullmatch(part)
        )
        if initials == letters:
            return Span(
                block.doc,
                block.start + match.start() + word.start(),
                block.start + len(text.rstrip()),
            )
    return None


def _group(
    span: Span,
    match: re.Match[str],
    group: str | int = 0,
    edge: str = " \t\r\n",
) -> Span:
    return trimmed(span.doc, span.start + match.start(group), span.start + match.end(group), edge)


def is_term(text: str) -> bool:
    """A short label with a complete ending, as required for index facets."""
    return is_label(text) and not _CONNECTOR.fullmatch(concept_key(text).rsplit(maxsplit=1)[-1])
