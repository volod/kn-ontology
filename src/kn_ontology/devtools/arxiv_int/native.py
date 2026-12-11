"""Read pinned arxiv-int occurrence, rendition, span, and chunk rows without changing them.

The binding names the producer commit, one inventory scan, and one or more renditions of the
scanned content. Each file is pinned by SHA-256 in the producer's own layout. The contract rows
are JSON Lines with the columns of the producer's ODCS datasets, beside its metadata sidecars.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field

from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.snapshot import ARTIFACT_PATH_PATTERN, LOGICAL_ID_PATTERN
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.snapshot.build import SourceArtifact

PRODUCER_COMMIT = "10ae006781577f783e1332906256aa57f7045d3b"
BINDING = "archive.json"
INVENTORY = "source-occurrences.jsonl"
DOCUMENTS = "extract/documents.jsonl"
DOCUMENT_META = "extract/documents.metadata.jsonl"
LINKS = "extract/occurrences.jsonl"
SPANS = "extract/spans.jsonl"
SPAN_META = "extract/spans.metadata.jsonl"
CHUNKS = "chunk/chunks.jsonl"
CHUNK_META = "chunk/chunks.metadata.jsonl"
_HEX32 = r"^[0-9a-f]{32}$"


class FilePin(StrictRow):
    path: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)


class InventoryPin(StrictRow):
    scan_id: str = Field(min_length=1)
    root: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    files: tuple[FilePin, ...] = Field(min_length=1)


class RenditionPin(StrictRow):
    name: str = Field(pattern=r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")
    generation_id: str = Field(min_length=1)
    extraction_snapshot: str = Field(pattern=_HEX32)
    extractor: str = Field(min_length=1)
    tool_version: str = Field(min_length=1)
    normalizer_id: str = Field(pattern=_HEX32)
    chunker_id: str = Field(pattern=_HEX32)
    root: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    files: tuple[FilePin, ...] = Field(min_length=1)


class Binding(StrictRow):
    schema_version: Literal["kn-ontology.arxiv-int-archive.v1"]
    producer_commit: str = Field(pattern=rf"^{PRODUCER_COMMIT}$")
    collection: str = Field(pattern=LOGICAL_ID_PATTERN)
    inventory: InventoryPin
    renditions: tuple[RenditionPin, ...] = Field(min_length=1)


class _NativeRow(StrictRow):
    """Only the columns the trial reads. The native files keep every column."""

    model_config = ConfigDict(extra="ignore")


class Occurrence(_NativeRow):
    occurrence_id: str
    silo_id: str
    relative_path: str
    scan_id: str
    content_hash: str | None
    container_path: str | None
    member_path: str | None
    status: str


class Link(_NativeRow):
    occurrence_id: str
    document_id: str
    silo_id: str
    relative_path: str
    member_path: list[str]
    reused_content: bool


class Document(_NativeRow):
    document_id: str
    content_hash: str
    extractor_profile: str
    media_type: str
    title: str
    text_chars: int
    generation_id: str


class DocumentMeta(_NativeRow):
    document_id: str
    raw_sha256: str
    text_sha256: str
    tool: str
    tool_metadata: dict[str, str]


class Span(_NativeRow):
    span_id: str
    document_id: str
    start_char: int | None
    end_char: int | None
    page: int | None
    kind: str


class SpanMeta(_NativeRow):
    span_id: str
    occurrence_id: str
    sheet: str | None
    cell_range: str | None
    row: int | None
    column: int | None
    bbox: dict[str, float] | None
    coordinate_space: str
    member_path: list[str]


class Chunk(_NativeRow):
    chunk_id: str
    document_id: str
    chunker_id: str
    ordinal: int
    text: str
    start_char: int
    end_char: int


class ChunkMeta(_NativeRow):
    chunk_id: str
    normalized_document_id: str
    kind: str
    language: str
    canonical_start: int
    canonical_end: int
    section_path: list[str]


@dataclass(frozen=True, slots=True)
class Rendition:
    """One extraction of the scanned content, with the views derived from it."""

    pin: RenditionPin
    artifacts: tuple[SourceArtifact, ...]
    document: Document
    meta: DocumentMeta
    links: tuple[Link, ...]
    spans: tuple[tuple[Span, SpanMeta], ...]
    chunks: tuple[tuple[Chunk, ChunkMeta], ...]
    text_path: str
    text: str
    canonical_path: str
    canonical: str


@dataclass(frozen=True, slots=True)
class Archive:
    root: Path
    binding: Binding
    inventory: tuple[SourceArtifact, ...]
    occurrences: tuple[Occurrence, ...]
    renditions: tuple[Rendition, ...]


def _pinned(folder: Path, pins: Sequence[FilePin]) -> dict[str, SourceArtifact]:
    rows: dict[str, SourceArtifact] = {}
    for pin in pins:
        data = (folder / pin.path).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin.sha256:
            raise ValueError(f"{pin.path}: bytes differ from the archive binding")
        if pin.path in rows:
            raise ValueError(f"{pin.path}: pinned twice")
        rows[pin.path] = SourceArtifact(pin.path, data, pin.sha256)
    return rows


def _lines[T: _NativeRow](files: dict[str, SourceArtifact], path: str, model: type[T]) -> list[T]:
    if path not in files:
        raise ValueError(f"rendition has no {path}")
    lines = files[path].data.decode("utf-8").split("\n")
    return [model.model_validate(json.loads(line)) for line in lines if line.strip()]


def _joined[R: _NativeRow, M: _NativeRow](
    rows: list[R], meta: list[M], key: str
) -> tuple[tuple[R, M], ...]:
    sidecars = {getattr(row, key): row for row in meta}
    if len(sidecars) != len(meta) or [getattr(row, key) for row in rows] != list(sidecars):
        raise ValueError(f"contract rows and sidecars disagree on {key}")
    return tuple((row, sidecars[getattr(row, key)]) for row in rows)


def _text(files: dict[str, SourceArtifact], path: str) -> str:
    if path not in files:
        raise ValueError(f"rendition has no {path}")
    return files[path].data.decode("utf-8")


def _rendition(root: Path, pin: RenditionPin) -> Rendition:
    files = _pinned(root / pin.root, pin.files)
    documents = _lines(files, DOCUMENTS, Document)
    meta = _lines(files, DOCUMENT_META, DocumentMeta)
    if len(documents) != 1 or [row.document_id for row in meta] != [documents[0].document_id]:
        raise ValueError(f"{pin.name}: the trial expects one document and its sidecar")
    document = documents[0]
    chunks = _joined(_lines(files, CHUNKS, Chunk), _lines(files, CHUNK_META, ChunkMeta), "chunk_id")
    normalized = {row.normalized_document_id for _, row in chunks}
    if len(normalized) != 1 or {row.chunker_id for row, _ in chunks} != {pin.chunker_id}:
        raise ValueError(f"{pin.name}: chunks name another normalization or chunker")
    if (document.extractor_profile, meta[0].tool_metadata.get("tool_version")) != (
        pin.extractor,
        pin.tool_version,
    ):
        raise ValueError(f"{pin.name}: document names another extractor or version")
    text_path = f"extract/text/{document.document_id}.txt"
    text = _text(files, text_path)
    if hashlib.sha256(files[text_path].data).hexdigest() != meta[0].text_sha256:
        raise ValueError(f"{pin.name}: text differs from the document sidecar")
    canonical_path = f"normalize/canonical/{normalized.pop()}.txt"
    links = tuple(_lines(files, LINKS, Link))
    spans = _joined(_lines(files, SPANS, Span), _lines(files, SPAN_META, SpanMeta), "span_id")
    named = (
        {row.document_id for row in links}
        | {row.document_id for row, _ in spans}
        | {row.document_id for row, _ in chunks}
    )
    if named != {document.document_id}:
        raise ValueError(f"{pin.name}: occurrences, spans, or chunks name another document")
    return Rendition(
        pin=pin,
        artifacts=tuple(files[path] for path in sorted(files)),
        document=document,
        meta=meta[0],
        links=links,
        spans=spans,
        chunks=chunks,
        text_path=text_path,
        text=text,
        canonical_path=canonical_path,
        canonical=_text(files, canonical_path),
    )


def read_archive(root: Path) -> Archive:
    """Read and digest-check every pinned file; refuse rows that contradict the binding."""
    root = root.resolve()
    binding = Binding.model_validate_json((root / BINDING).read_bytes())
    inventory = _pinned(root / binding.inventory.root, binding.inventory.files)
    occurrences = tuple(_lines(inventory, INVENTORY, Occurrence))
    if {row.scan_id for row in occurrences} != {binding.inventory.scan_id}:
        raise ValueError("inventory rows name another scan")
    renditions = tuple(_rendition(root, pin) for pin in binding.renditions)
    if len({row.pin.name for row in renditions}) != len(renditions):
        raise ValueError("rendition names repeat")
    return Archive(
        root=root,
        binding=binding,
        inventory=tuple(inventory[path] for path in sorted(inventory)),
        occurrences=occurrences,
        renditions=renditions,
    )
