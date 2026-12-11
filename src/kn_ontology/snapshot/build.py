"""Build a deterministic source snapshot and compare two snapshots of one collection.

The producer supplies each refreshed source's artifact bytes. A complete build retires every
source of the base that it omits; a partial build carries such a source forward unchanged and
marks it unrefreshed. Only an explicit withdrawal removes a source from a partial view. Input
order never matters: sources, artifacts, and provenance are sorted before anything is digested.
"""

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.snapshot import (
    ChangeKind,
    Completeness,
    ProvenanceEntry,
    RetiredSource,
    RetirementReason,
    SnapshotArtifact,
    SnapshotChange,
    SnapshotSource,
    SourceRevision,
    SourceSnapshot,
    content_sha256,
    revision_id,
    snapshot_id,
)
from kn_ontology.contracts.taxonomy import SHA256_PATTERN


class SnapshotError(ValueError):
    """Refused snapshot input, or a manifest that does not validate."""


class SnapshotIntegrityError(SnapshotError):
    """Stored snapshot data that no longer matches its recorded digest."""


@dataclass(frozen=True, slots=True)
class SourceArtifact:
    """One artifact's bytes; ``sha256`` is the producer's declared digest, checked if given."""

    path: str
    data: bytes
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class SourceInput:
    """One refreshed source: its logical ID, every artifact, and its citation, if any."""

    source_id: str
    artifacts: tuple[SourceArtifact, ...]
    citation: str | None = None


def source_revision(source: SourceInput) -> SourceRevision:
    """The revision these artifacts make, refused for a duplicate path or a wrong digest."""
    rows = []
    for item in sorted(source.artifacts, key=lambda row: row.path):
        actual = hashlib.sha256(item.data).hexdigest()
        if item.sha256 is not None and not re.fullmatch(SHA256_PATTERN, item.sha256):
            raise SnapshotError(f"{source.source_id}/{item.path}: invalid SHA-256 digest")
        if item.sha256 is not None and item.sha256 != actual:
            raise SnapshotError(f"{source.source_id}/{item.path}: bytes differ from the digest")
        rows.append({"path": item.path, "sha256": actual, "size": len(item.data)})
    if len({row["path"] for row in rows}) != len(rows):
        raise SnapshotError(f"{source.source_id}: duplicate artifact path")
    try:
        artifacts = [SnapshotArtifact.model_validate(row) for row in rows]
        content = content_sha256(artifacts)
        return SourceRevision(
            source_id=source.source_id,
            revision_id=revision_id(source.source_id, content),
            content_sha256=content,
            artifacts=artifacts,
            citation=source.citation,
        )
    except ValidationError as error:
        raise SnapshotError(f"{source.source_id}: {_first_error(error)}") from error


def build_snapshot(
    collection: str,
    sources: Sequence[SourceInput],
    *,
    base: SourceSnapshot | None = None,
    completeness: Completeness = "complete",
    withdrawn: Iterable[str] = (),
    provenance: Sequence[ProvenanceEntry] = (),
) -> SourceSnapshot:
    """The snapshot that follows ``base`` with these refreshed sources and withdrawals."""
    if base is not None and base.collection != collection:
        raise SnapshotError(f"base snapshot belongs to collection {base.collection}")
    refreshed: dict[str, SourceRevision] = {}
    for source in sources:
        if source.source_id in refreshed:
            raise SnapshotError(f"duplicate source key: {source.source_id}")
        refreshed[source.source_id] = source_revision(source)
    before = {} if base is None else {row.source_id: row for row in base.sources}
    gone = _withdrawals(withdrawn, before, refreshed)
    view, retired = _next_view(base, refreshed, gone, completeness)
    manifest = {
        "schema_id": SourceSnapshot.model_fields["schema_id"].default,
        "schema_version": SourceSnapshot.model_fields["schema_version"].default,
        "kind": SourceSnapshot.model_fields["kind"].default,
        "collection": collection,
        "base": None if base is None else base.snapshot_id,
        "completeness": completeness,
        "provenance": _provenance(provenance),
        "sources": [row.model_dump(mode="json") for row in view],
        "retired": [row.model_dump(mode="json") for row in retired],
        "changes": [row.model_dump(mode="json") for row in _changes(before, view, retired)],
    }
    return _validated({**manifest, "snapshot_id": snapshot_id(manifest)})


def compare_snapshots(old: SourceSnapshot | None, new: SourceSnapshot) -> list[SnapshotChange]:
    """How ``new`` differs from any earlier snapshot of its collection, by source ID.

    For a snapshot and its base this equals the snapshot's recorded ``changes``.
    """
    if old is not None and old.collection != new.collection:
        raise SnapshotError("snapshots of different collections are not comparable")
    before = {} if old is None else {row.source_id: row for row in old.sources}
    return _changes(before, new.sources, new.retired)


def snapshot_bytes(snapshot: SourceSnapshot) -> bytes:
    """The manifest's canonical bytes: sorted keys, two-space indent, ASCII, final newline."""
    return json_bytes(snapshot.model_dump(mode="json"))


def read_snapshot(payload: bytes) -> SourceSnapshot:
    """A manifest from its bytes, refused when any field or digest does not validate."""
    try:
        return SourceSnapshot.model_validate_json(payload)
    except ValidationError as error:
        raise SnapshotIntegrityError(f"invalid snapshot manifest: {_first_error(error)}") from error


def _withdrawals(
    withdrawn: Iterable[str],
    before: Mapping[str, SnapshotSource],
    refreshed: Mapping[str, SourceRevision],
) -> set[str]:
    gone = set(withdrawn)
    for key in sorted(gone):
        if key not in before:
            raise SnapshotError(f"cannot withdraw {key}: not in the base snapshot's view")
        if key in refreshed:
            raise SnapshotError(f"cannot both refresh and withdraw {key}")
    return gone


def _next_view(
    base: SourceSnapshot | None,
    refreshed: Mapping[str, SourceRevision],
    gone: set[str],
    completeness: Completeness,
) -> tuple[list[SnapshotSource], list[RetiredSource]]:
    """The sources in view and the retired ones, each sorted by source ID."""
    view = {key: _in_view(row, refreshed=True) for key, row in refreshed.items()}
    retired = {} if base is None else {row.source_id: row for row in base.retired}
    for key in refreshed:
        retired.pop(key, None)
    for row in () if base is None else base.sources:
        key = row.source_id
        if key in gone:
            retired[key] = _retire(row, "withdrawn")
        elif key not in view and completeness == "partial":
            view[key] = _in_view(row, refreshed=False)
        elif key not in view:
            retired[key] = _retire(row, "retired")
    return [view[key] for key in sorted(view)], [retired[key] for key in sorted(retired)]


def _in_view(row: SourceRevision, *, refreshed: bool) -> SnapshotSource:
    fields = row.model_dump(exclude={"refreshed", "reason"})
    return SnapshotSource.model_validate({**fields, "refreshed": refreshed})


def _retire(row: SnapshotSource, reason: RetirementReason) -> RetiredSource:
    fields = row.model_dump(exclude={"refreshed"})
    return RetiredSource.model_validate({**fields, "reason": reason})


def _provenance(rows: Sequence[ProvenanceEntry]) -> list[dict[str, object]]:
    ordered = sorted(rows, key=lambda row: (row.kind, row.name))
    keys = [(row.kind, row.name) for row in ordered]
    if len(set(keys)) != len(keys):
        raise SnapshotError("duplicate provenance entry")
    return [row.model_dump(mode="json") for row in ordered]


def _changes(
    before: Mapping[str, SnapshotSource],
    sources: Sequence[SnapshotSource],
    retired: Sequence[RetiredSource],
) -> list[SnapshotChange]:
    rows: list[SnapshotChange] = []
    for source in sources:
        old = before.get(source.source_id)
        kind = _view_change(old, source)
        if kind is not None:
            rows.append(
                SnapshotChange(
                    source_id=source.source_id,
                    kind=kind,
                    revision_id=source.revision_id,
                    previous_revision_id=None if old is None else old.revision_id,
                )
            )
    for gone in retired:
        old = before.get(gone.source_id)
        if old is not None:
            rows.append(
                SnapshotChange(
                    source_id=gone.source_id,
                    kind=gone.reason,
                    previous_revision_id=old.revision_id,
                )
            )
    return sorted(rows, key=lambda row: row.source_id)


def _view_change(old: SnapshotSource | None, new: SnapshotSource) -> ChangeKind | None:
    if old is None:
        return "added"
    if old.revision_id != new.revision_id:
        return "revised"
    if not new.refreshed:
        return "unrefreshed"
    return "metadata" if old.citation != new.citation else None


def _validated(manifest: Mapping[str, object]) -> SourceSnapshot:
    try:
        return SourceSnapshot.model_validate_json(json_bytes(manifest))
    except ValidationError as error:
        raise SnapshotError(f"invalid snapshot: {_first_error(error)}") from error


def _first_error(error: ValidationError) -> str:
    detail = error.errors(include_url=False)[0]
    place = ".".join(str(part) for part in detail["loc"])
    return f"{place}: {detail['msg']}" if place else str(detail["msg"])
