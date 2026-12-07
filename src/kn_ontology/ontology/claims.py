"""What the book's apparatus and passages claim, before any claim is accepted.

A reader proposes claims with their printed spans. `assemble` decides which claims the evidence
supports and turns the rest into review proposals.
"""

import re
from dataclasses import dataclass, field

from kn_ontology.contracts.evidence import EvidenceRole, EvidenceSpan
from kn_ontology.contracts.ontology import (
    ConceptSource,
    RelationKind,
)
from kn_ontology.ontology.documents import SourceDoc

_LIST = re.compile(r"\s*(?:;|,\s*and\s+|,\s*or\s+|,|\s+and\s+|\s+or\s+)\s*")


@dataclass(frozen=True, slots=True)
class Span:
    """A printed span of one projected document.

    ``cuts`` are ``[start, end)`` ranges the text leaves out: a hyphen and line break where a
    printed line wraps inside a word. Evidence and taint still cover the whole span.
    """

    doc: SourceDoc
    start: int
    end: int
    cuts: tuple[tuple[int, int], ...] = ()

    @property
    def text(self) -> str:
        if not self.cuts:
            return self.doc.text[self.start : self.end]
        pieces: list[str] = []
        cursor = self.start
        for left, right in self.cuts:
            pieces.append(self.doc.text[cursor:left])
            cursor = right
        pieces.append(self.doc.text[cursor : self.end])
        return "".join(pieces)

    @property
    def tainted(self) -> bool:
        return self.doc.tainted(self.start, self.end)

    @property
    def masked(self) -> str:
        """The text of an uncut span with each unresolved token turned to as many letters."""
        return self.doc.masked(self.start, self.end)

    @property
    def readable(self) -> str:
        """The text with each unresolved token kept, so a proposal preserves the source."""
        return " ".join(self.text.split())

    def evidence(self, role: EvidenceRole, method: str) -> list[EvidenceSpan]:
        return self.doc.evidence(self.start, self.end, role, method)


def trimmed(doc: SourceDoc, start: int, end: int, edge: str = " \t\r\n") -> Span:
    """The span without the characters in ``edge`` at either end."""
    while start < end and doc.text[start] in edge:
        start += 1
    while end > start and doc.text[end - 1] in edge:
        end -= 1
    return Span(doc, start, end)


def list_items(within: Span, start: int, end: int) -> list[Span]:
    """The items of a printed list ``A, B, and C`` inside ``within``, as their own spans."""
    doc, base = within.doc, within.start
    items: list[Span] = []
    cursor = start
    for match in _LIST.finditer(within.text, start, end):
        items.append(trimmed(doc, base + cursor, base + match.start(), " \t\r\n.,;:"))
        cursor = match.end()
    items.append(trimmed(doc, base + cursor, base + end, " \t\r\n.,;:"))
    return [item for item in items if item.end > item.start]


@dataclass(slots=True)
class Locator:
    """One printed page an index line names."""

    printed: str
    pdf_page: int | None
    span: Span
    heading: str
    subentry: str = ""
    fitted: bool = False


@dataclass(slots=True)
class TermClaim:
    """A term the book prints as a term: a glossary headword or an index heading."""

    label: Span
    source: ConceptSource
    method: str
    definition: Span | None = None
    entry: Span | None = None
    locators: list[Locator] = field(default_factory=list)
    sense: int | None = None


@dataclass(frozen=True, slots=True)
class AliasClaim:
    """``alias`` names the concept that ``owner`` names, or the one ``claim`` defines."""

    alias: Span
    owner: Span
    method: str
    claim: TermClaim | None = None


@dataclass(frozen=True, slots=True)
class RelationClaim:
    """``subject`` ``kind`` ``obj`` as printed in ``statement``."""

    kind: RelationKind
    subject: Span
    obj: Span
    statement: Span
    method: str
    claim: TermClaim | None = None


@dataclass(slots=True)
class Claims:
    """Every claim one reading pass found."""

    terms: list[TermClaim] = field(default_factory=list)
    aliases: list[AliasClaim] = field(default_factory=list)
    relations: list[RelationClaim] = field(default_factory=list)

    def extend(self, other: "Claims") -> None:
        self.terms.extend(other.terms)
        self.aliases.extend(other.aliases)
        self.relations.extend(other.relations)
