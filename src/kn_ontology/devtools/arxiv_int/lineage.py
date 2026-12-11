"""Follow one content hash across renditions, and probe the failures a reader must see."""

from dataclasses import replace

from pydantic import JsonValue

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.contracts.anchors import AnchorDiagnostic, EvidenceAnchor, TextEvidence
from kn_ontology.contracts.passages import Passage, PassageCatalog
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.devtools.arxiv_int.claims import CLAIMS, anchored_statements
from kn_ontology.devtools.arxiv_int.compare import native_citation
from kn_ontology.devtools.arxiv_int.native import INVENTORY, Archive, Rendition
from kn_ontology.devtools.arxiv_int.project import (
    NativeReader,
    Published,
    record_reference,
    resolver,
    text_reference,
)

Row = dict[str, JsonValue]


def _passages(catalog: PassageCatalog) -> dict[str, Passage]:
    return {row.key: row for partition in catalog.partitions for row in partition.passages}


def _slice(rendition: Rendition, key: str) -> str:
    chunk = next(row for row, _ in rendition.chunks if row.chunk_id == key)
    return rendition.text[chunk.start_char : chunk.end_char]


def _chunk_change(
    key: str, pair: tuple[Rendition, Rendition], passages: tuple[dict[str, Passage], ...]
) -> tuple[Row, bool]:
    """How one chunk ID fared, and whether the interface kept the two renditions apart."""
    before, after = pair
    old, new = passages[0].get(key), passages[1].get(key)
    if old is None or new is None:
        return {"chunk_id": key, "change": "retired" if new is None else "new"}, True
    same_text = _slice(before, key) == _slice(after, key)
    row: Row = {
        "chunk_id": key,
        "change": "unchanged" if same_text else "collision",
        "native_citation_identical": native_citation(before, key) == native_citation(after, key),
        "same_passage_id": old.passage_id == new.passage_id,
        "same_passage_revision_id": old.passage_revision_id == new.passage_revision_id,
        "same_reference": old.reference == new.reference,
    }
    # Both cases keep the passage ID; only the text decides its revision ID. The reference
    # always names the rendition, so a native citation that collides opens the right text.
    kept = old.passage_id == new.passage_id and old.reference != new.reference
    return row, kept and (old.passage_revision_id == new.passage_revision_id) == same_text


def _stale(older: PassageCatalog, rendition: Rendition, current: EvidenceResolver) -> Row:
    codes, exact = [], []
    for passage in _passages(older).values():
        outcome = current.resolve(passage.reference)
        codes.append(outcome.code if isinstance(outcome, AnchorDiagnostic) else "current")
        kept = current.resolve(passage.reference, allow_historical=True)
        exact.append(
            isinstance(kept, EvidenceAnchor)
            and not kept.current
            and isinstance(kept.evidence, TextEvidence)
            and kept.evidence.text == _slice(rendition, passage.key)
        )
    found: list[JsonValue] = [*sorted(set(codes))]
    return {"codes": found, "historical_exact": all(exact), "count": len(exact)}


def renditions(
    archive: Archive, published: Published, catalogs: list[PassageCatalog]
) -> tuple[Row, dict[str, bool]]:
    """Native rendition keys, revision identities, and how each chunk ID fared."""
    current = resolver(published)
    rows: list[JsonValue] = [
        {
            "name": row.pin.name,
            "tool_version": row.pin.tool_version,
            "native_key": [row.document.content_hash, row.document.extractor_profile],
            "document_id": row.document.document_id,
            "source_id": revision.source_id,
            "revision_id": revision.revision_id,
            "snapshot_id": snapshot.snapshot_id,
        }
        for row, revision, snapshot in zip(
            archive.renditions, published.revisions, published.snapshots, strict=True
        )
    ]
    changes: list[JsonValue] = []
    stale: list[JsonValue] = []
    kept, historical = True, True
    for index in range(1, len(archive.renditions)):
        pair = (archive.renditions[index - 1], archive.renditions[index])
        tables = (_passages(catalogs[index - 1]), _passages(catalogs[index]))
        for key in sorted(tables[0] | tables[1]):
            change, ok = _chunk_change(key, pair, tables)
            changes.append(change)
            kept &= ok
        aged = _stale(catalogs[index - 1], pair[0], current)
        historical &= aged["codes"] == ["superseded-revision"] and aged["historical_exact"] is True
        stale.append(aged)
    keys = {
        (row.document.content_hash, row.document.extractor_profile) for row in archive.renditions
    }
    revisions = {row.revision_id for row in published.revisions}
    single = len({row.source_id for row in published.revisions}) == 1
    record: Row = {
        "renditions": rows,
        "native_key_shared": len(keys) == 1,
        "chunks": changes,
        "stale": stale,
    }
    checks = {
        "shared_content": single and _occurrences_shared(archive),
        "rendition_identity": single and len(revisions) == len(published.revisions) and kept,
        "historical_exact": historical and bool(stale),
    }
    return record, checks


def _occurrences_shared(archive: Archive) -> bool:
    """Every rendition maps each scanned copy of its content, and there are at least two."""
    for rendition in archive.renditions:
        copies = {
            row.occurrence_id
            for row in archive.occurrences
            if row.content_hash == rendition.document.content_hash
        }
        if len(copies) < 2 or {row.occurrence_id for row in rendition.links} != copies:
            return False
    return True


class _Tampered:
    """Serves one artifact with its first byte changed, as a replaced file would read."""

    def __init__(self, reader: NativeReader, path: str) -> None:
        self.reader, self.path = reader, path

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        data = self.reader.artifact(revision, path)
        return bytes([data[0] ^ 1]) + data[1:] if path == self.path else data


def controls(archive: Archive, published: Published) -> tuple[Row, bool]:
    """A reference past the text, an unknown occurrence, replaced bytes, and a wrong unit."""
    rendition, revision = archive.renditions[-1], published.revisions[-1]
    current = resolver(published)
    size = len(rendition.text)
    probes = {
        "out-of-range": current.resolve(
            text_reference(revision, rendition.text_path, size - 1, size + 4)
        ),
        "unknown-record": current.resolve(
            record_reference(published.inventory, INVENTORY, "0" * 64)
        ),
        "artifact-integrity": EvidenceResolver(
            published.history(),
            _Tampered(published.reader, rendition.text_path),
            current.resolvers,
            current.admit,
        ).resolve(text_reference(revision, rendition.text_path, 0, 4)),
    }
    found: Row = {
        name: row.model_dump(mode="json") if isinstance(row, AnchorDiagnostic) else "resolved"
        for name, row in probes.items()
    }
    wrong = (replace(CLAIMS[0], unit="degF"),)
    units = anchored_statements(rendition, revision, wrong).report.diagnostics
    found["unit"] = [row.model_dump(mode="json") for row in units]
    passed = all(
        isinstance(row, AnchorDiagnostic) and row.code == name for name, row in probes.items()
    ) and [row.code for row in units] == ["unit"]
    return found, passed
