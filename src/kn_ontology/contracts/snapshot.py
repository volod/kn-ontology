"""An immutable, content-addressed snapshot of a producer's source collection.

A **source revision** is one source's artifacts, named by path with their digests. Its
``content_sha256`` derives from the artifacts alone and its ``revision_id`` from the logical
source ID and that content, so an edit creates exactly one new revision and identical input
always reproduces the same one. A source's citation is display metadata beside the revision: it
never enters either digest. The ``snapshot_id`` derives from every other manifest field, so a
manifest that was edited after publication no longer validates.
"""

import hashlib
import json
from collections.abc import Sequence
from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.port import source_citation

SOURCE_SNAPSHOT_SCHEMA_ID: Literal["kn-ontology.source-snapshot"] = "kn-ontology.source-snapshot"
SOURCE_SNAPSHOT_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
# A producer namespace, a colon, and the producer's own lowercase key, e.g. ``book-ocr:pulse``.
LOGICAL_ID_PATTERN = r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*:[a-z0-9]+(?:[._/-][a-z0-9]+)*$"
REVISION_ID_PATTERN = r"^rev-[0-9a-f]{64}$"
SNAPSHOT_ID_PATTERN = r"^snap-[0-9a-f]{64}$"
# Relative POSIX segments that never start with a dot, so `.` and `..` cannot appear.
ARTIFACT_PATH_PATTERN = r"^[A-Za-z0-9_-][A-Za-z0-9._-]*(?:/[A-Za-z0-9_-][A-Za-z0-9._-]*)*$"
REVISION_PREFIX = "rev-"
SNAPSHOT_PREFIX = "snap-"

Completeness = Literal["complete", "partial"]
ProvenanceKind = Literal["extractor", "profile", "review", "scheme", "other"]
RetirementReason = Literal["withdrawn", "retired"]
ChangeKind = Literal["added", "revised", "metadata", "unrefreshed", "withdrawn", "retired"]
# The change kinds that leave a source in the view, each with the revision it shows.
IN_VIEW_CHANGES: frozenset[str] = frozenset({"added", "revised", "metadata", "unrefreshed"})


def canonical_digest(value: object) -> str:
    """The SHA-256 of a JSON value's compact, key-sorted, ASCII encoding."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


class SnapshotArtifact(StrictRow):
    """One artifact of a source revision, as the producer published its bytes."""

    path: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)
    size: int = Field(ge=0)


def content_sha256(artifacts: Sequence[SnapshotArtifact]) -> str:
    """The digest of a revision's content: every artifact path, digest, and size."""
    return canonical_digest([[row.path, row.sha256, row.size] for row in artifacts])


def revision_id(source_id: str, content: str) -> str:
    """One source's revision of this content; equal content of two sources stays distinct."""
    return REVISION_PREFIX + canonical_digest([source_id, content])


class SourceRevision(StrictRow):
    """An immutable source revision and the citation recorded with it."""

    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    revision_id: str = Field(pattern=REVISION_ID_PATTERN)
    content_sha256: str = Field(pattern=SHA256_PATTERN)
    artifacts: list[SnapshotArtifact] = Field(min_length=1)
    citation: str | None = None

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        paths = [row.path for row in self.artifacts]
        if paths != sorted(set(paths)):
            raise ValueError("revision artifacts must have unique paths in sorted order")
        source_citation(self.citation)
        content = content_sha256(self.artifacts)
        if self.content_sha256 != content:
            raise ValueError("revision content digest does not match its artifacts")
        if self.revision_id != revision_id(self.source_id, content):
            raise ValueError("revision ID does not match its source and content")
        return self


class SnapshotSource(SourceRevision):
    """A source in the snapshot's view; ``refreshed`` is false when a partial build carried it."""

    refreshed: bool


class RetiredSource(SourceRevision):
    """The last revision of a source that left the view, kept so its evidence stays readable."""

    reason: RetirementReason


class SnapshotChange(StrictRow):
    """How one source differs from the base snapshot; unchanged sources have no row."""

    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    kind: ChangeKind
    revision_id: str | None = Field(default=None, pattern=REVISION_ID_PATTERN)
    previous_revision_id: str | None = Field(default=None, pattern=REVISION_ID_PATTERN)

    @model_validator(mode="after")
    def _check_revisions(self) -> Self:
        current, previous = self.revision_id, self.previous_revision_id
        if self.kind == "added":
            valid = current is not None and previous is None
        elif self.kind == "revised":
            valid = current is not None and previous is not None and current != previous
        elif self.kind in IN_VIEW_CHANGES:
            valid = current is not None and current == previous
        else:
            valid = current is None and previous is not None
        if not valid:
            raise ValueError(f"a {self.kind} change names the wrong revisions")
        return self


class ProvenanceEntry(StrictRow):
    """An extractor, profile, review record, or scheme that affected the snapshot."""

    kind: ProvenanceKind
    name: str = Field(min_length=1)
    version: str | None = Field(default=None, min_length=1)
    sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def _check_pinned(self) -> Self:
        if self.version is None and self.sha256 is None:
            raise ValueError("provenance needs a version or a digest")
        return self


class SourceSnapshot(ArtifactContract):
    """A collection's view, retired sources, build provenance, and changes from the base."""

    schema_id: Literal["kn-ontology.source-snapshot"] = SOURCE_SNAPSHOT_SCHEMA_ID
    schema_version: Literal["1.0.0"] = SOURCE_SNAPSHOT_SCHEMA_VERSION
    kind: Literal["source-snapshot"] = "source-snapshot"
    snapshot_id: str = Field(pattern=SNAPSHOT_ID_PATTERN)
    collection: str = Field(pattern=LOGICAL_ID_PATTERN)
    base: str | None = Field(default=None, pattern=SNAPSHOT_ID_PATTERN)
    completeness: Completeness
    provenance: list[ProvenanceEntry]
    sources: list[SnapshotSource]
    retired: list[RetiredSource]
    changes: list[SnapshotChange]

    @model_validator(mode="after")
    def _check_manifest(self) -> Self:
        _require_sorted("provenance", [(row.kind, row.name) for row in self.provenance])
        _require_sorted("sources", [row.source_id for row in self.sources])
        _require_sorted("retired", [row.source_id for row in self.retired])
        _require_sorted("changes", [row.source_id for row in self.changes])
        if {row.source_id for row in self.sources} & {row.source_id for row in self.retired}:
            raise ValueError("a source cannot be both in view and retired")
        _check_changes(self)
        if self.snapshot_id != snapshot_id(self.model_dump(mode="json")):
            raise ValueError("snapshot ID does not match the manifest")
        return self


def snapshot_id(manifest: dict[str, object]) -> str:
    """The ID of a dumped manifest: the digest of every field except the ID itself."""
    return SNAPSHOT_PREFIX + canonical_digest(
        {key: value for key, value in manifest.items() if key != "snapshot_id"}
    )


def _require_sorted[K: (str, tuple[str, str])](name: str, keys: list[K]) -> None:
    if keys != sorted(set(keys)):
        raise ValueError(f"snapshot {name} must have unique keys in sorted order")


def _check_changes(snapshot: SourceSnapshot) -> None:
    """The changes must describe this view: each carried source, addition, and retirement."""
    changes = {row.source_id: row for row in snapshot.changes}
    for source in snapshot.sources:
        _check_in_view(snapshot, source, changes.pop(source.source_id, None))
    retired = {row.source_id: row for row in snapshot.retired}
    for change in changes.values():
        gone = retired.get(change.source_id)
        if (
            gone is None
            or change.kind != gone.reason
            or change.previous_revision_id != gone.revision_id
        ):
            raise ValueError(f"changes misdescribe source {change.source_id}")
    if snapshot.base is None and snapshot.retired:
        raise ValueError("a first snapshot has no retired sources")
    if snapshot.completeness == "complete" and not all(row.refreshed for row in snapshot.sources):
        raise ValueError("a complete snapshot refreshes every source in its view")


def _check_in_view(
    snapshot: SourceSnapshot, source: SnapshotSource, change: SnapshotChange | None
) -> None:
    kind = None if change is None else change.kind
    if source.refreshed == (kind == "unrefreshed") or (
        change is not None and change.revision_id != source.revision_id
    ):
        raise ValueError(f"changes misdescribe source {source.source_id}")
    if snapshot.base is None and kind != "added":
        raise ValueError("every source of a first snapshot is added")
