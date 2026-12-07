"""The documents an evidence source supplies, and how a span of one becomes evidence.

A producer splits each document into the printed blocks it came from (`Fragment`) and names the
spans that are not evidence (`SourceDoc.markers`: its unresolved-reading tokens). A block the
producer marks as a whole is tainted. Evidence is cited block by block, so every row opens one
place a reader can check.
"""

from bisect import bisect_right
from dataclasses import dataclass
from operator import attrgetter
from typing import Literal

from kn_ontology.contracts.evidence import (
    EvidenceRole,
    EvidenceSpan,
    NoteLocator,
    PageLocator,
)

# What a document's section is: the glossary, the index, running text, or a printed term list.
DocRole = Literal["glossary", "index", "body", "acronyms", "symbols", "nomenclature"]


@dataclass(frozen=True, slots=True)
class Fragment:
    """One printed block's characters in a document, and the place a reader opens for it."""

    char_start: int
    char_end: int
    tainted: bool
    page: PageLocator | None = None
    note: NoteLocator | None = None

    def cite(
        self, doc_id: str, start: int, end: int, role: EvidenceRole, method: str
    ) -> EvidenceSpan:
        return EvidenceSpan(
            role=role,
            method=method,
            doc_id=doc_id,
            char_start=start,
            char_end=end,
            locators=[locator for locator in (self.page, self.note) if locator is not None],
        )


@dataclass(frozen=True, slots=True)
class SourceDoc:
    """One document, the role its section plays, and where each block sits.

    ``markers`` are the ``[start, end)`` spans the producer could not read, in order.
    """

    doc_id: str
    node_id: str
    role: DocRole
    text: str
    fragments: tuple[Fragment, ...]
    markers: tuple[tuple[int, int], ...]

    def tainted(self, start: int, end: int) -> bool:
        """True when an unresolved token or a block marker touches ``[start, end)``."""
        if any(left < end and start < right for left, right in self.markers):
            return True
        return any(
            item.tainted and item.char_start < end and start < item.char_end
            for item in self.fragments
        )

    def evidence(self, start: int, end: int, role: EvidenceRole, method: str) -> list[EvidenceSpan]:
        """One evidence row per block the span covers, clipped to that block."""
        rows: list[EvidenceSpan] = []
        first = bisect_right(self.fragments, start, key=attrgetter("char_end"))
        for index in range(first, len(self.fragments)):
            item = self.fragments[index]
            if item.char_start >= end:
                break
            left, right = max(start, item.char_start), min(end, item.char_end)
            if right <= left or not self.text[left:right].strip():
                continue
            rows.append(item.cite(self.doc_id, left, right, role, method))
        return rows

    def resolved(self, start: int, end: int, role: EvidenceRole, method: str) -> list[EvidenceSpan]:
        """Cite the entire span or refuse markers, tainted blocks, and generated text."""
        if not 0 <= start < end <= len(self.text):
            return []
        # A marker inside the span, or one the span cuts, is unresolved text.
        marker = bisect_right(self.markers, (start, end))
        if marker and self.markers[marker - 1][1] > start:
            return []
        if marker < len(self.markers) and self.markers[marker][0] < end:
            return []
        rows = self.evidence(start, end, role, method)
        cursor = start
        for row in rows:
            block = self.fragments[
                bisect_right(self.fragments, row.char_start, key=attrgetter("char_end"))
            ]
            if block.tainted or self.text[cursor : row.char_start].strip():
                return []
            cursor = row.char_end
        return rows if not self.text[cursor:end].strip() else []

    def borders_marker(self, start: int, end: int) -> bool:
        """An adjacent marker can stand for another character of the same term."""
        before = bisect_right(self.markers, (start, start))
        after = bisect_right(self.markers, (end, end))
        return (before > 0 and self.markers[before - 1][1] == start) or (
            after < len(self.markers) and self.markers[after][0] == end
        )

    def unmarked(self, start: int, end: int) -> list[tuple[int, int]]:
        """The parts of ``[start, end)`` between the markers that lie wholly inside it."""
        parts: list[tuple[int, int]] = []
        cursor = start
        for left, right in self._inside(start, end):
            parts.append((cursor, left))
            cursor = right
        parts.append((cursor, end))
        return parts

    def masked(self, start: int, end: int) -> str:
        """``text[start:end]`` with each marker wholly inside it turned to as many letters."""
        pieces: list[str] = []
        cursor = start
        for left, right in self._inside(start, end):
            pieces += [self.text[cursor:left], "x" * (right - left)]
            cursor = right
        pieces.append(self.text[cursor:end])
        return "".join(pieces)

    def _inside(self, start: int, end: int) -> list[tuple[int, int]]:
        return [(left, right) for left, right in self.markers if start <= left and right <= end]
