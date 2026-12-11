"""The pinned producer's identity formulas, recomputed over its exported rows.

Occurrence keys hash the silo, path, and container members. The document ID hashes only the
content hash. Span and chunk keys derive from that document ID, so neither carries the rendition.
"""

import hashlib
import json

from kn_ontology.devtools.arxiv_int.native import Archive, Chunk, ChunkMeta, Occurrence, Span


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def occurrence_key(row: Occurrence) -> str:
    members = json.loads(row.member_path) if row.member_path else []
    return _sha(json.dumps([row.silo_id, row.relative_path, members], ensure_ascii=True))


def document_key(content_hash: str) -> str:
    return _sha(f"document:{content_hash}")


def span_key(row: Span, index: int) -> str:
    return _sha(
        json.dumps(
            [row.document_id, index, row.start_char, row.end_char, row.kind], ensure_ascii=True
        )
    )


def chunk_key(row: Chunk, meta: ChunkMeta) -> str:
    return _sha(
        f"chunk:{row.document_id}:{row.chunker_id}:{meta.kind}:"
        f"{meta.canonical_start}:{meta.canonical_end}:{row.ordinal}"
    )


def identity_findings(archive: Archive) -> list[str]:
    """Native IDs that the pinned formulas do not reproduce; empty for a faithful export."""
    found = [
        f"occurrence {row.occurrence_id}"
        for row in archive.occurrences
        if occurrence_key(row) != row.occurrence_id
    ]
    for rendition in archive.renditions:
        document = rendition.document
        if document_key(document.content_hash) != document.document_id:
            found.append(f"{rendition.pin.name}: document {document.document_id}")
        found.extend(
            f"{rendition.pin.name}: span {row.span_id}"
            for index, (row, _) in enumerate(rendition.spans)
            if span_key(row, index) != row.span_id
        )
        found.extend(
            f"{rendition.pin.name}: chunk {row.chunk_id}"
            for row, meta in rendition.chunks
            if chunk_key(row, meta) != row.chunk_id
        )
    return found
