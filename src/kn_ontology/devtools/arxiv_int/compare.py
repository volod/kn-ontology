"""Compare the producer's own anchors with the citations the shared interface returns."""

from dataclasses import dataclass

from pydantic import JsonValue

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.contracts.anchors import (
    EvidenceAnchor,
    EvidenceReference,
    RecordEvidence,
    TextEvidence,
    TextSelector,
)
from kn_ontology.contracts.evidence import EvidenceLocator, PageLocator
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.devtools.arxiv_int.native import CHUNKS, INVENTORY, SPAN_META, SPANS, Rendition
from kn_ontology.devtools.arxiv_int.project import (
    pages_between,
    record_reference,
    text_reference,
)
from kn_ontology.passages.search import PassageHit, PassageIndex

Row = dict[str, JsonValue]
# A query and the ordinal of the native chunk a reader of the report expects first.
QUERIES = (
    ("bearing temperature", 2),
    ("operator's commissioning sheet", 1),
    ("confirm shaft alignment", 2),
    ("maintenance log", 2),
    ("insulation resistance", 1),
)
CARRIED = ("bbox", "row", "column", "sheet", "cell_range", "member_path")
# The document revision, the inventory revision, and the resolver that opens both.
Context = tuple[SourceRevision, SourceRevision, EvidenceResolver]


def _opened(opener: EvidenceResolver, reference: EvidenceReference) -> JsonValue:
    outcome = opener.resolve(reference)
    if not isinstance(outcome, EvidenceAnchor):
        return {"code": outcome.code}
    evidence = outcome.evidence
    if isinstance(evidence, TextEvidence):
        return evidence.text
    return evidence.value if isinstance(evidence, RecordEvidence) else None


def _page_check(
    opener: EvidenceResolver, revision: SourceRevision, start: int, locator: PageLocator
) -> bool:
    span = _opened(opener, record_reference(revision, SPANS, locator.block_id))
    if not isinstance(span, dict):
        return False
    begin, end = span.get("start_char"), span.get("end_char")
    return (
        span.get("page") == locator.page
        and isinstance(begin, int)
        and isinstance(end, int)
        and (begin <= start < end or begin >= start)
    )


def _occurrences(
    rendition: Rendition, inventory: SourceRevision, opener: EvidenceResolver
) -> tuple[list[JsonValue], bool]:
    rows: list[JsonValue] = []
    matched = True
    for link in rendition.links:
        found = _opened(opener, record_reference(inventory, INVENTORY, link.occurrence_id))
        if not isinstance(found, dict):
            rows.append({"occurrence_id": link.occurrence_id, "opened": found})
            matched = False
            continue
        names = ("occurrence_id", "silo_id", "relative_path", "scan_id", "content_hash")
        rows.append({name: found.get(name) for name in names})
        matched &= (found.get("silo_id"), found.get("relative_path")) == (
            link.silo_id,
            link.relative_path,
        ) and found.get("content_hash") == rendition.document.content_hash
    return rows, matched


def native_citation(rendition: Rendition, chunk_id: str) -> Row:
    """The producer's lexical citation row for one chunk (``ChunkCitation.as_json_dict``)."""
    chunk = next(row for row, _ in rendition.chunks if row.chunk_id == chunk_id)
    return {
        "chunkId": chunk.chunk_id,
        "chunkerId": chunk.chunker_id,
        "documentId": chunk.document_id,
        "endChar": chunk.end_char,
        "startChar": chunk.start_char,
    }


@dataclass(frozen=True, slots=True)
class Cited:
    """Returned citations beside native anchors, and each query's first native chunk."""

    rows: list[Row]
    leads: list[Row]
    matched: bool
    led: bool


def _passed(checks: Row) -> bool:
    return bool(checks) and all(value is True for value in checks.values())


def _cite(query: str, rank: int, hit: PassageHit, rendition: Rendition, context: Context) -> Row:
    revision, inventory, opener = context
    passage = hit.passage
    native = native_citation(rendition, passage.key)
    selector = passage.reference.selector
    if not isinstance(selector, TextSelector):
        raise ValueError(f"{passage.passage_id} has no text selector")
    start, end = selector.char_start, selector.char_end
    occurrences, occurrence_match = _occurrences(rendition, inventory, opener)
    chunker = _opened(opener, record_reference(revision, CHUNKS, passage.key, "chunker_id"))
    checks: dict[str, JsonValue] = {
        "chunk": (passage.key, passage.document_id) == (native["chunkId"], native["documentId"]),
        "span": (start, end) == (native["startChar"], native["endChar"]),
        "text": _opened(opener, passage.reference) == rendition.text[start:end] == passage.text,
        "page": bool(selector.locators)
        and all(
            isinstance(row, PageLocator) and _page_check(opener, revision, start, row)
            for row in selector.locators
        ),
        "chunker": chunker == native["chunkerId"],
        "occurrences": occurrence_match and len(occurrences) == len(rendition.links),
    }
    return {
        "query": query,
        "rank": rank,
        "passage_id": passage.passage_id,
        "passage_revision_id": passage.passage_revision_id,
        "native": native,
        "reference": passage.reference.model_dump(mode="json"),
        "pages": list(pages_between(rendition, start, end)),
        "occurrences": occurrences,
        "checks": checks,
    }


def citations(rendition: Rendition, catalog: PassageCatalog, context: Context) -> Cited:
    """Every returned citation compared with native anchors, and each query's expected lead."""
    index = PassageIndex(catalog)
    ordinals = {row.chunk_id: row.ordinal for row, _ in rendition.chunks}
    rows: list[Row] = []
    leads: list[Row] = []
    matched, led = True, True
    for query, expected in QUERIES:
        hits = index.search(query).hits
        for rank, hit in enumerate(hits, 1):
            row = _cite(query, rank, hit, rendition, context)
            matched &= isinstance(row["checks"], dict) and _passed(row["checks"])
            rows.append(row)
        first = ordinals.get(hits[0].passage.key) if hits else None
        led &= first == expected
        leads.append({"query": query, "expected": expected, "first": first})
    return Cited(rows, leads, matched and bool(rows), led)


def _carried(meta: dict[str, JsonValue], name: str) -> bool:
    value = meta.get(name)
    return value is not None and value != [] and value != ""


def spans(
    rendition: Rendition, revision: SourceRevision, opener: EvidenceResolver
) -> tuple[list[Row], bool]:
    """Each native span opened as text, and its other coordinates opened as record fields."""
    rows: list[Row] = []
    exact = True
    for span, meta in rendition.spans:
        native = meta.model_dump(mode="json")
        row: Row = {"span_id": span.span_id, "kind": span.kind, "page": span.page}
        start, end = span.start_char, span.end_char
        if start is None or end is None or end <= start:
            row["text"] = "unrepresentable"
        else:
            locators: list[EvidenceLocator] = (
                [PageLocator(kind="page", page=span.page, block_id=span.span_id)]
                if span.page
                else []
            )
            reference = text_reference(revision, rendition.text_path, start, end, locators)
            row["text"] = _opened(opener, reference) == rendition.text[start:end]
        fields: Row = {
            name: _opened(opener, record_reference(revision, SPAN_META, span.span_id, name))
            == native[name]
            for name in CARRIED
            if _carried(native, name)
        }
        row["coordinate_space"] = meta.coordinate_space
        row["record_fields"] = fields
        exact &= row["text"] is True and all(value is True for value in fields.values())
        rows.append(row)
    return rows, exact and bool(rows)


def canonical(
    rendition: Rendition, revision: SourceRevision, opener: EvidenceResolver
) -> tuple[list[Row], bool]:
    """Each chunk's canonical offsets opened in the producer's canonical view."""
    rows: list[Row] = [
        {
            "chunk_id": chunk.chunk_id,
            "canonical": _opened(
                opener,
                text_reference(
                    revision, rendition.canonical_path, meta.canonical_start, meta.canonical_end
                ),
            )
            == chunk.text,
            "original_equals_canonical": rendition.text[chunk.start_char : chunk.end_char]
            == chunk.text,
        }
        for chunk, meta in rendition.chunks
    ]
    return rows, bool(rows) and all(row["canonical"] is True for row in rows)
