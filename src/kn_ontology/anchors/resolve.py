"""Resolve evidence references against a producer's snapshot history.

Resolution checks, in order: the caller's access policy, then that the reference names a known
source revision that is current (or, when the caller allows it, any retained revision), that the
artifact belongs to that revision with the recorded digest, and that the stored bytes still match
it. A selector resolver for the selector's kind then opens the evidence. Every failure becomes an
`AnchorDiagnostic` with a distinct status and code; nothing is opened for a denied reference, and
the shared `EvidenceAnchors` record holds only resolved evidence.
"""

import hashlib
import json
import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from pydantic import ValidationError

from kn_ontology.contracts.anchors import (
    CODE_STATUS,
    AnchorCode,
    AnchorDiagnostic,
    AnchoredValue,
    AnchorStatus,
    EvidenceAnchor,
    EvidenceAnchors,
    EvidenceReference,
    payload_reference_id,
    reference_id,
)
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.snapshot import SnapshotArtifact, SourceRevision, SourceSnapshot
from kn_ontology.snapshot.build import SnapshotIntegrityError

LOGGER = logging.getLogger(__name__)

# What a caller passes: a typed reference, or its JSON object as another producer exchanged it.
ReferenceInput = EvidenceReference | Mapping[str, object]
# The caller's audience policy: True admits the reference; it sees only the reference itself.
AccessPolicy = Callable[[EvidenceReference], bool]


class AnchorFailure(Exception):
    """Why a reference cannot be resolved; a selector resolver raises it for its own checks."""

    def __init__(self, code: AnchorCode, detail: str) -> None:
        super().__init__(detail)
        self.code: AnchorCode = code
        self.detail = detail

    @property
    def status(self) -> AnchorStatus:
        return CODE_STATUS[self.code]


class ArtifactReader(Protocol):
    """Opens one artifact of a recorded revision; `LocalSnapshotPublisher` is one."""

    def artifact(self, revision: SourceRevision, path: str) -> bytes: ...


@dataclass(frozen=True, slots=True)
class AnchorTarget:
    """A located, admitted, digest-checked artifact and the reference that selects in it."""

    reference: EvidenceReference
    revision: SourceRevision
    data: bytes


class SelectorResolver(Protocol):
    """Opens one selector kind in a target's bytes, or raises `AnchorFailure`."""

    def resolve(self, target: AnchorTarget) -> AnchoredValue: ...


@dataclass(frozen=True, slots=True)
class AnchorReport:
    """The shareable evidence record and the diagnostics the resolving producer keeps."""

    evidence: EvidenceAnchors
    diagnostics: tuple[AnchorDiagnostic, ...]


def read_reference(payload: Mapping[str, object]) -> EvidenceReference:
    """A reference from its JSON object; refused with `AnchorFailure` when it does not validate."""
    try:
        return EvidenceReference.model_validate_json(json.dumps(dict(payload)))
    except (TypeError, ValueError) as error:
        raise AnchorFailure(*_reference_problem(error)) from error


class EvidenceResolver:
    """References resolved against ``history``: the current snapshot first, then its bases."""

    def __init__(
        self,
        history: Sequence[SourceSnapshot],
        reader: ArtifactReader,
        resolvers: Mapping[str, SelectorResolver],
        admit: AccessPolicy,
    ) -> None:
        if not history:
            raise ValueError("evidence resolution needs at least one snapshot")
        if len({row.collection for row in history}) != 1:
            raise ValueError("snapshot history mixes collections")
        self.snapshot = history[0]
        self.reader = reader
        self.resolvers = dict(resolvers)
        self.admit = admit
        self._current = {row.source_id: row.revision_id for row in self.snapshot.sources}
        self._known: dict[tuple[str, str], SourceRevision] = {}
        for snapshot in reversed(history):
            for row in (*snapshot.sources, *snapshot.retired):
                self._known[(row.source_id, row.revision_id)] = row
        self._sources = {key for key, _ in self._known}

    def resolve(
        self, reference: ReferenceInput, *, allow_historical: bool = False
    ) -> EvidenceAnchor | AnchorDiagnostic:
        """The evidence the reference opens, or a diagnostic; never raises for a bad reference."""
        if isinstance(reference, EvidenceReference):
            parsed = reference
        else:
            try:
                parsed = read_reference(reference)
            except AnchorFailure as failure:
                return _diagnostic(_payload_id(reference), failure)
        key = reference_id(parsed)
        try:
            evidence, current = self._open(parsed, allow_historical)
        except AnchorFailure as failure:
            return _diagnostic(key, failure)
        return EvidenceAnchor(
            reference_id=key, reference=parsed, current=current, evidence=evidence
        )

    def resolve_all(
        self, references: Iterable[ReferenceInput], *, allow_historical: bool = False
    ) -> AnchorReport:
        """Each distinct reference resolved once, sorted by reference ID, in any input order."""
        anchors: dict[str, EvidenceAnchor] = {}
        diagnostics: dict[str, AnchorDiagnostic] = {}
        for reference in references:
            outcome = self.resolve(reference, allow_historical=allow_historical)
            if isinstance(outcome, EvidenceAnchor):
                anchors[outcome.reference_id] = outcome
            else:
                diagnostics[outcome.reference_id] = outcome
        LOGGER.info("Resolved %d references; %d diagnostics", len(anchors), len(diagnostics))
        evidence = EvidenceAnchors(
            collection=self.snapshot.collection,
            snapshot_id=self.snapshot.snapshot_id,
            anchors=[anchors[key] for key in sorted(anchors)],
        )
        return AnchorReport(evidence, tuple(diagnostics[key] for key in sorted(diagnostics)))

    def _open(
        self, reference: EvidenceReference, allow_historical: bool
    ) -> tuple[AnchoredValue, bool]:
        if not self.admit(reference):
            raise AnchorFailure("access-denied", f"{reference.source_id} is not admitted")
        revision, current = self._locate(reference, allow_historical)
        row = _artifact_row(revision, reference)
        resolver = self.resolvers.get(reference.selector.kind)
        if resolver is None:
            raise AnchorFailure("unknown-selector", f"no {reference.selector.kind} resolver")
        data = read_artifact(self.reader, revision, row)
        return resolver.resolve(AnchorTarget(reference, revision, data)), current

    def _locate(
        self, reference: EvidenceReference, allow_historical: bool
    ) -> tuple[SourceRevision, bool]:
        source, wanted = reference.source_id, reference.revision_id
        revision = self._known.get((source, wanted))
        if revision is None:
            code: AnchorCode = "unknown-revision" if source in self._sources else "unknown-source"
            raise AnchorFailure(code, f"{source} has no recorded revision {wanted}")
        latest = self._current.get(source)
        current = latest == wanted
        if not current and not allow_historical:
            if latest is None:
                raise AnchorFailure("withdrawn-source", f"{source} left the current view")
            raise AnchorFailure("superseded-revision", f"{source} is now at {latest}")
        return revision, current


def read_artifact(reader: ArtifactReader, revision: SourceRevision, row: SnapshotArtifact) -> bytes:
    """Read an admitted artifact and verify its bytes against its manifest row."""
    place = f"{revision.source_id}/{row.path}"
    try:
        data = reader.artifact(revision, row.path)
    except SnapshotIntegrityError as error:
        raise AnchorFailure("artifact-integrity", f"{place}: {error}") from error
    if len(data) != row.size or hashlib.sha256(data).hexdigest() != row.sha256:
        raise AnchorFailure("artifact-integrity", f"{place}: bytes differ from the digest")
    return data


def diagnostics_bytes(diagnostics: Iterable[AnchorDiagnostic]) -> bytes:
    """The diagnostics' canonical JSON bytes, in the order given."""
    return json_bytes([row.model_dump(mode="json") for row in diagnostics])


def anchors_bytes(record: EvidenceAnchors) -> bytes:
    """The evidence record's canonical bytes: sorted keys, two-space indent, ASCII."""
    return json_bytes(record.model_dump(mode="json"))


def _artifact_row(revision: SourceRevision, reference: EvidenceReference) -> SnapshotArtifact:
    row = next((item for item in revision.artifacts if item.path == reference.artifact), None)
    if row is None:
        raise AnchorFailure(
            "unknown-artifact", f"{revision.revision_id} has no {reference.artifact}"
        )
    if row.sha256 != reference.artifact_sha256:
        raise AnchorFailure("digest-mismatch", f"{reference.artifact} was recorded as {row.sha256}")
    return row


def _diagnostic(key: str, failure: AnchorFailure) -> AnchorDiagnostic:
    return AnchorDiagnostic(
        reference_id=key, status=failure.status, code=failure.code, detail=failure.detail
    )


def _payload_id(reference: Mapping[str, object]) -> str:
    """The identity of a payload that is no reference: its JSON digest, or its sorted items'."""
    try:
        return payload_reference_id(dict(reference))
    except (TypeError, ValueError):
        return payload_reference_id(repr(sorted(reference.items(), key=lambda item: item[0])))


def _reference_problem(error: Exception) -> tuple[AnchorCode, str]:
    if not isinstance(error, ValidationError):
        return "malformed-reference", f"not a JSON reference: {error}"
    details = error.errors(include_url=False)
    if any(row["type"] == "union_tag_invalid" for row in details):
        return "unknown-selector", "the selector kind is not text, media, or record"
    if any(row["type"] == "missing" and row["loc"][-1:] == ("timebase",) for row in details):
        return "missing-timebase", "a media selector needs a timebase"
    first = details[0]
    place = ".".join(str(part) for part in first["loc"])
    return "malformed-reference", f"{place}: {first['msg']}" if place else str(first["msg"])
