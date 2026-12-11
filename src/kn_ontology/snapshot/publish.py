"""A local reference publisher: content-addressed artifacts and manifests under one folder.

Publication writes every new artifact, then the manifest, and only then moves the ``CURRENT``
pointer, each by an atomic rename. A build that fails at any step leaves the previous snapshot
current and every earlier artifact readable, and a retry reproduces the same manifest bytes. Reads
verify every digest. One writer at a time: the caller serializes publications to a folder.
Producers that keep snapshots elsewhere can use `build_snapshot` with their own storage.
"""

import hashlib
import logging
import os
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from kn_ontology.contracts.snapshot import (
    SNAPSHOT_ID_PATTERN,
    Completeness,
    ProvenanceEntry,
    SourceRevision,
    SourceSnapshot,
)
from kn_ontology.snapshot.build import (
    SnapshotError,
    SnapshotIntegrityError,
    SourceInput,
    build_snapshot,
    read_snapshot,
    snapshot_bytes,
)

LOGGER = logging.getLogger(__name__)
OBJECTS_DIRNAME = "objects"
MANIFESTS_DIRNAME = "manifests"
CURRENT_NAME = "CURRENT"
MANIFEST_SUFFIX = ".json"
# Leading digest characters that name an object's fan-out folder.
FANOUT_WIDTH = 2


class LocalSnapshotPublisher:
    """Snapshots of one collection, kept in ``root`` with each artifact stored once."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def current(self) -> SourceSnapshot | None:
        """The published snapshot, or None before the first publication."""
        pointer = self.root / CURRENT_NAME
        if not pointer.is_file():
            return None
        return self.snapshot(pointer.read_text(encoding="ascii").strip())

    def snapshot(self, snapshot_id: str) -> SourceSnapshot:
        """A published or retained manifest, refused when it is missing or was altered."""
        if not _is_snapshot_id(snapshot_id):
            raise SnapshotError(f"not a snapshot ID: {snapshot_id!r}")
        path = self._manifest_path(snapshot_id)
        if not path.is_file():
            raise SnapshotIntegrityError(f"snapshot manifest is missing: {snapshot_id}")
        loaded = read_snapshot(path.read_bytes())
        if loaded.snapshot_id != snapshot_id:
            raise SnapshotIntegrityError(f"manifest {path.name} holds {loaded.snapshot_id}")
        return loaded

    def history(self) -> list[SourceSnapshot]:
        """The current snapshot and each base before it, newest first."""
        found: list[SourceSnapshot] = []
        snapshot = self.current()
        while snapshot is not None:
            found.append(snapshot)
            snapshot = None if snapshot.base is None else self.snapshot(snapshot.base)
        return found

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        """One artifact of any recorded revision, verified against its digest and size."""
        row = next((item for item in revision.artifacts if item.path == path), None)
        if row is None:
            raise SnapshotError(f"{revision.revision_id} has no artifact {path}")
        stored = self._object_path(row.sha256)
        if not stored.is_file():
            raise SnapshotIntegrityError(f"artifact bytes are missing: {revision.source_id}/{path}")
        data = stored.read_bytes()
        if len(data) != row.size or hashlib.sha256(data).hexdigest() != row.sha256:
            raise SnapshotIntegrityError(
                f"artifact bytes were altered: {revision.source_id}/{path}"
            )
        return data

    def publish(
        self,
        collection: str,
        sources: Sequence[SourceInput],
        *,
        completeness: Completeness = "complete",
        withdrawn: Iterable[str] = (),
        provenance: Sequence[ProvenanceEntry] = (),
    ) -> SourceSnapshot:
        """Build on the current snapshot, store new artifacts, and publish the manifest."""
        snapshot = build_snapshot(
            collection,
            sources,
            base=self.current(),
            completeness=completeness,
            withdrawn=withdrawn,
            provenance=provenance,
        )
        for source in sources:
            for item in source.artifacts:
                self._store_object(item.data)
        _write_atomic(self._manifest_path(snapshot.snapshot_id), snapshot_bytes(snapshot))
        _write_atomic(self.root / CURRENT_NAME, f"{snapshot.snapshot_id}\n".encode("ascii"))
        LOGGER.info("Published snapshot %s of %s", snapshot.snapshot_id, collection)
        return snapshot

    def _store_object(self, data: bytes) -> None:
        digest = hashlib.sha256(data).hexdigest()
        path = self._object_path(digest)
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            return
        _write_atomic(path, data)

    def _object_path(self, digest: str) -> Path:
        return self.root / OBJECTS_DIRNAME / digest[:FANOUT_WIDTH] / digest

    def _manifest_path(self, snapshot_id: str) -> Path:
        return self.root / MANIFESTS_DIRNAME / f"{snapshot_id}{MANIFEST_SUFFIX}"


def _is_snapshot_id(text: str) -> bool:
    return re.fullmatch(SNAPSHOT_ID_PATTERN, text) is not None


def _write_atomic(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` by renaming a finished sibling file over it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
