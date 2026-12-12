"""Project pinned arxiv-int renditions into snapshots, passages, and evidence references.

The content hash names one source, and each rendition of that content is one of its revisions.
The inventory is a second source whose records name every occurrence. Artifacts are the
producer's own files: the snapshot records their digests, and a reader opens them in place.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kn_ontology.anchors.resolve import AnchorTarget, EvidenceResolver
from kn_ontology.anchors.selectors import (
    RecordResolver,
    RecordTable,
    TextResolver,
    json_lines_records,
)
from kn_ontology.contracts.anchors import EvidenceReference, RecordSelector, TextSelector
from kn_ontology.contracts.evidence import EvidenceLocator, PageLocator
from kn_ontology.contracts.passages import PassageCatalog, PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import ProvenanceEntry, SourceRevision, SourceSnapshot
from kn_ontology.devtools.arxiv_int.native import (
    CHUNK_META,
    CHUNKS,
    DOCUMENT_META,
    DOCUMENTS,
    INVENTORY,
    LINKS,
    PRODUCER_COMMIT,
    SPAN_META,
    SPANS,
    Archive,
    Rendition,
)
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.snapshot.build import (
    SnapshotIntegrityError,
    SourceInput,
    build_snapshot,
    source_revision,
)

INVENTORY_SOURCE = "arxiv-int:inventory"
DOCUMENT_PREFIX = "arxiv-int:document/"
INVENTORY_META = "source-occurrences.metadata.jsonl"
KEY_FIELDS = {
    INVENTORY: "occurrence_id",
    INVENTORY_META: "occurrence_id",
    DOCUMENTS: "document_id",
    DOCUMENT_META: "document_id",
    LINKS: "occurrence_id",
    SPANS: "span_id",
    SPAN_META: "span_id",
    CHUNKS: "chunk_id",
    CHUNK_META: "chunk_id",
}


class NativeReader:
    """Opens a recorded artifact where the producer keeps it; nothing is copied."""

    def __init__(self, locations: Mapping[tuple[str, str], Path]) -> None:
        self.locations = dict(locations)

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        location = self.locations.get((revision.revision_id, path))
        if location is None:
            raise SnapshotIntegrityError(f"{revision.revision_id} has no native file {path}")
        try:
            return location.read_bytes()
        except OSError as error:
            raise SnapshotIntegrityError(f"{path}: {error.strerror}") from error


def native_records(target: AnchorTarget) -> RecordTable:
    """The producer's rows in one JSON Lines artifact, keyed by their contract identity."""
    key = KEY_FIELDS.get(target.reference.artifact)
    return {} if key is None else json_lines_records(key)(target)


@dataclass(frozen=True, slots=True)
class Published:
    """Snapshots oldest first, one document revision per rendition, and the in-place reader."""

    snapshots: tuple[SourceSnapshot, ...]
    revisions: tuple[SourceRevision, ...]
    inventory: SourceRevision
    reader: NativeReader

    def history(self, upto: int | None = None) -> list[SourceSnapshot]:
        """Newest first, ending at the snapshot of rendition ``upto`` when given."""
        last = len(self.snapshots) if upto is None else upto + 1
        return list(reversed(self.snapshots[:last]))


def document_source(rendition: Rendition) -> str:
    return DOCUMENT_PREFIX + rendition.document.document_id


def _provenance(rendition: Rendition) -> list[ProvenanceEntry]:
    pin = rendition.pin
    return [
        ProvenanceEntry(kind="extractor", name=pin.extractor, version=pin.tool_version),
        ProvenanceEntry(kind="other", name="arxiv-int", version=PRODUCER_COMMIT),
        ProvenanceEntry(kind="other", name="arxiv-int-chunker", version=pin.chunker_id),
        ProvenanceEntry(kind="other", name="arxiv-int-normalizer", version=pin.normalizer_id),
        ProvenanceEntry(
            kind="other",
            name="arxiv-int-extraction",
            version=f"{pin.generation_id}/{pin.extraction_snapshot}",
        ),
    ]


def publish(archive: Archive) -> Published:
    """Record each rendition as the next snapshot; the inventory stays one unchanged source."""
    root = archive.root
    inventory = SourceInput(
        INVENTORY_SOURCE,
        archive.inventory,
        citation=f"arxiv-int inventory {archive.binding.inventory.scan_id}",
    )
    scanned = source_revision(inventory)
    folder = root / archive.binding.inventory.root
    locations = {(scanned.revision_id, row.path): folder / row.path for row in archive.inventory}
    snapshots: list[SourceSnapshot] = []
    revisions: list[SourceRevision] = []
    for rendition in archive.renditions:
        source = SourceInput(
            document_source(rendition), rendition.artifacts, citation=rendition.document.title
        )
        revision = source_revision(source)
        place = root / rendition.pin.root
        locations.update(
            ((revision.revision_id, row.path), place / row.path) for row in rendition.artifacts
        )
        snapshots.append(
            build_snapshot(
                archive.binding.collection,
                [inventory, source],
                base=snapshots[-1] if snapshots else None,
                provenance=_provenance(rendition),
            )
        )
        revisions.append(revision)
    return Published(tuple(snapshots), tuple(revisions), scanned, NativeReader(locations))


def resolver(published: Published, upto: int | None = None) -> EvidenceResolver:
    return EvidenceResolver(
        published.history(upto),
        published.reader,
        {"text": TextResolver(), "record": RecordResolver(native_records)},
        lambda reference: reference.source_id.startswith("arxiv-int:"),
    )


def _digest(revision: SourceRevision, path: str) -> str:
    row = next((item for item in revision.artifacts if item.path == path), None)
    if row is None:
        raise ValueError(f"{revision.revision_id} has no artifact {path}")
    return row.sha256


def text_reference(
    revision: SourceRevision,
    path: str,
    start: int,
    end: int,
    locators: list[EvidenceLocator] | None = None,
) -> EvidenceReference:
    return EvidenceReference(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        artifact=path,
        artifact_sha256=_digest(revision, path),
        selector=TextSelector(kind="text", char_start=start, char_end=end, locators=locators or []),
    )


def record_reference(
    revision: SourceRevision, path: str, key: str, field: str | None = None
) -> EvidenceReference:
    return EvidenceReference(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        artifact=path,
        artifact_sha256=_digest(revision, path),
        selector=RecordSelector(kind="record", key=key, field=field),
    )


@dataclass(frozen=True, slots=True)
class Placed:
    """A native span with a character range and a page."""

    start: int
    end: int
    page: int
    span_id: str


def placed(rendition: Rendition) -> list[Placed]:
    rows = [
        Placed(row.start_char, row.end_char, row.page, row.span_id)
        for row, _ in rendition.spans
        if row.start_char is not None and row.end_char is not None and row.page is not None
    ]
    return sorted(rows, key=lambda row: (row.start, row.end))


def page_locators(rendition: Rendition, start: int) -> list[EvidenceLocator]:
    """The page and span ID of the first paged span that holds ``start`` or follows it."""
    rows = placed(rendition)
    holding = [row for row in rows if row.start <= start < row.end]
    after = [row for row in rows if row.start >= start]
    opened = next(iter(holding or after), None)
    if opened is None or opened.page < 1:
        return []
    return [PageLocator(kind="page", page=opened.page, block_id=opened.span_id)]


def pages_between(rendition: Rendition, start: int, end: int) -> list[int]:
    """Every page the characters in ``[start, end)`` fall on, as the producer's spans place them."""
    return sorted({row.page for row in placed(rendition) if row.start < end and start < row.end})


def passages(rendition: Rendition, revision: SourceRevision) -> SourcePassages:
    """One passage per native chunk, opened in the extracted text at its original offsets."""
    return SourcePassages(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        passages=tuple(
            PassageSpec(
                document_id=chunk.document_id,
                section_path=tuple(meta.section_path),
                key=chunk.chunk_id,
                ordinal=chunk.ordinal,
                language=meta.language,
                artifact=rendition.text_path,
                selector=TextSelector(
                    kind="text",
                    char_start=chunk.start_char,
                    char_end=chunk.end_char,
                    locators=page_locators(rendition, chunk.start_char),
                ),
            )
            for chunk, meta in rendition.chunks
        ),
    )


def catalog(published: Published, archive: Archive, index: int) -> PassageCatalog:
    rendition, revision = archive.renditions[index], published.revisions[index]
    return build_passage_catalog(
        published.snapshots[index],
        published.reader,
        [passages(rendition, revision)],
        completeness="complete",
    )
