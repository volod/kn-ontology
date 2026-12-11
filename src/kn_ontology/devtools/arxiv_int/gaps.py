"""How each native arxiv-int selector crosses the interface, and how often the trial used it."""

from collections.abc import Callable
from typing import Literal

from pydantic import JsonValue

from kn_ontology.devtools.arxiv_int.native import Rendition
from kn_ontology.devtools.arxiv_int.project import pages_between

Row = dict[str, JsonValue]
Status = Literal["represented", "partial", "record-field", "not-representable"]
Counter = Callable[[Rendition], int]


def _anchored(row: Rendition) -> int:
    return len(row.spans) + len(row.chunks)


def _paged(row: Rendition) -> int:
    return sum(span.page is not None for span, _ in row.spans)


def _multi_page(row: Rendition) -> int:
    return sum(len(pages_between(row, c.start_char, c.end_char)) > 1 for c, _ in row.chunks)


def _chunks(row: Rendition) -> int:
    return len(row.chunks)


def _boxed(row: Rendition) -> int:
    return sum(meta.bbox is not None for _, meta in row.spans)


def _cells(row: Rendition) -> int:
    return sum(meta.row is not None or meta.column is not None for _, meta in row.spans)


def _sheets(row: Rendition) -> int:
    return sum(bool(meta.sheet or meta.cell_range) for _, meta in row.spans)


def _members(row: Rendition) -> int:
    return sum(bool(link.member_path) for link in row.links)


def _tables(row: Rendition) -> int:
    return sum(meta.kind == "table" for _, meta in row.chunks)


_SIDECAR = "record field of the span sidecar"
GAPS: tuple[tuple[str, str, Status, Counter], ...] = (
    (
        "character span in the extracted text",
        "text selector on extract/text/<document>.txt",
        "represented",
        _anchored,
    ),
    ("span page", "page locator; the native span ID is the block ID", "represented", _paged),
    (
        "pages a chunk covers",
        "the locator names the page where the chunk opens",
        "partial",
        _multi_page,
    ),
    (
        "canonical (normalized) chunk offsets",
        "text selector on normalize/canonical/<normalized-document>.txt",
        "represented",
        _chunks,
    ),
    ("bounding box", _SIDECAR, "record-field", _boxed),
    ("table row and column", _SIDECAR, "record-field", _cells),
    ("sheet and cell range", _SIDECAR, "record-field", _sheets),
    ("container member path", "record field of the occurrence row", "record-field", _members),
    (
        "repeated table header in chunk text",
        "none: passage text is the exact source slice",
        "not-representable",
        _tables,
    ),
)


def selector_gaps(renditions: tuple[Rendition, ...]) -> list[Row]:
    """How each native selector crosses the interface, with how often the fixture used it."""
    rows: list[Row] = []
    for native, interface, status, counter in GAPS:
        observed = sum(counter(row) for row in renditions)
        rows.append(
            {
                "native": native,
                "interface": interface,
                "status": status,
                "observed": observed,
                "exercised": observed > 0,
            }
        )
    return rows
