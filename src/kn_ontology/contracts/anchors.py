"""Versioned evidence references into a source revision, and the evidence they resolve to.

An **evidence reference** names a source revision, one of its artifacts with the digest the
snapshot recorded, and a **selector** inside it: a half-open character span of a text artifact,
a half-open interval of a media stream in an explicit timebase, or a record by its stable producer
key with an optional field. A producer resolves the reference against its snapshots. Resolution
returns **anchored evidence**, which the producer may share, or a **diagnostic** with a distinct
status, which it keeps. The `kn-ontology.evidence-anchors` record holds only admitted evidence.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceLocator
from kn_ontology.contracts.snapshot import (
    ARTIFACT_PATH_PATTERN,
    LOGICAL_ID_PATTERN,
    REVISION_ID_PATTERN,
    SNAPSHOT_ID_PATTERN,
    canonical_digest,
)
from kn_ontology.contracts.taxonomy import SHA256_PATTERN

EVIDENCE_ANCHORS_SCHEMA_ID: Literal["kn-ontology.evidence-anchors"] = "kn-ontology.evidence-anchors"
EVIDENCE_ANCHORS_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
REFERENCE_ID_PATTERN = r"^ref-[0-9a-f]{64}$"
REFERENCE_PREFIX = "ref-"

SelectorKind = Literal["text", "media", "record"]
AnchorStatus = Literal["invalid", "stale", "unresolved", "inaccessible"]
AnchorCode = Literal[
    "malformed-reference",
    "missing-timebase",
    "out-of-range",
    "digest-mismatch",
    "artifact-integrity",
    "undecodable",
    "ambiguous-key",
    "superseded-revision",
    "withdrawn-source",
    "unknown-source",
    "unknown-revision",
    "unknown-artifact",
    "unknown-selector",
    "unknown-stream",
    "stream-without-timebase",
    "unknown-record",
    "unknown-field",
    "access-denied",
]
# Every diagnostic code belongs to exactly one status, so a caller can branch on either.
CODE_STATUS: dict[str, AnchorStatus] = {
    "malformed-reference": "invalid",
    "missing-timebase": "invalid",
    "out-of-range": "invalid",
    "digest-mismatch": "invalid",
    "artifact-integrity": "invalid",
    "undecodable": "invalid",
    "ambiguous-key": "invalid",
    "superseded-revision": "stale",
    "withdrawn-source": "stale",
    "unknown-source": "unresolved",
    "unknown-revision": "unresolved",
    "unknown-artifact": "unresolved",
    "unknown-selector": "unresolved",
    "unknown-stream": "unresolved",
    "stream-without-timebase": "unresolved",
    "unknown-record": "unresolved",
    "unknown-field": "unresolved",
    "access-denied": "inaccessible",
}


class Timebase(StrictRow):
    """Seconds per tick as an exact fraction, for example 1/1000 or 1001/30000."""

    numerator: int = Field(ge=1)
    denominator: int = Field(ge=1)


class TextSelector(StrictRow):
    """A half-open character span of a UTF-8 text artifact, with optional producer locators."""

    kind: Literal["text"]
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)
    locators: list[EvidenceLocator] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def _check_span(self) -> Self:
        if self.char_end <= self.char_start:
            raise ValueError("text selector span is empty")
        if len({item.kind for item in self.locators}) != len(self.locators):
            raise ValueError("text selector locators must have distinct kinds")
        return self


class MediaSelector(StrictRow):
    """A half-open interval of ticks in one stream, counted in the selector's own timebase."""

    kind: Literal["media"]
    stream: str = Field(min_length=1)
    timebase: Timebase
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _check_interval(self) -> Self:
        if self.end <= self.start:
            raise ValueError("media selector interval is empty")
        return self


class RecordSelector(StrictRow):
    """One record by its stable producer key and, optionally, one of its fields."""

    kind: Literal["record"]
    key: str = Field(min_length=1)
    field: str | None = Field(default=None, min_length=1)


Selector = Annotated[TextSelector | MediaSelector | RecordSelector, Field(discriminator="kind")]


class EvidenceReference(StrictRow):
    """A selector inside one artifact of one source revision, pinned by the artifact's digest."""

    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    revision_id: str = Field(pattern=REVISION_ID_PATTERN)
    artifact: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    artifact_sha256: str = Field(pattern=SHA256_PATTERN)
    selector: Selector


def reference_id(reference: EvidenceReference) -> str:
    """The reference's stable identity: the digest of its canonical JSON."""
    return payload_reference_id(reference.model_dump(mode="json"))


def payload_reference_id(payload: object) -> str:
    """The identity of a reference's JSON payload, also for one that does not validate."""
    return REFERENCE_PREFIX + canonical_digest(payload)


class TextEvidence(StrictRow):
    """The exact characters the text selector names."""

    kind: Literal["text"]
    text: str = Field(min_length=1)


class MediaEvidence(StrictRow):
    """The stream's own ticks that cover the selected interval: the range a player seeks."""

    kind: Literal["media"]
    stream: str = Field(min_length=1)
    timebase: Timebase
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _check_interval(self) -> Self:
        if self.end <= self.start:
            raise ValueError("media evidence interval is empty")
        return self


class RecordEvidence(StrictRow):
    """A record's key, the selected field or None for the whole record, and its value."""

    kind: Literal["record"]
    key: str = Field(min_length=1)
    field: str | None = Field(default=None, min_length=1)
    value: JsonValue


AnchoredValue = Annotated[
    TextEvidence | MediaEvidence | RecordEvidence, Field(discriminator="kind")
]


class EvidenceAnchor(StrictRow):
    """A resolved reference and what it opened; ``current`` is false for a retained revision."""

    reference_id: str = Field(pattern=REFERENCE_ID_PATTERN)
    reference: EvidenceReference
    current: bool
    evidence: AnchoredValue

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        if self.reference_id != reference_id(self.reference):
            raise ValueError("anchor reference ID does not match its reference")
        if self.evidence.kind != self.reference.selector.kind:
            raise ValueError("anchor evidence kind differs from its selector kind")
        return self


class AnchorDiagnostic(StrictRow):
    """Why a reference produced no evidence; kept by the resolving producer, never shared."""

    reference_id: str = Field(pattern=REFERENCE_ID_PATTERN)
    status: AnchorStatus
    code: AnchorCode
    detail: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        if CODE_STATUS[self.code] != self.status:
            raise ValueError(f"diagnostic {self.code} has status {CODE_STATUS[self.code]}")
        return self


class EvidenceAnchors(ArtifactContract):
    """The admitted evidence of one collection's references, resolved against one snapshot."""

    schema_id: Literal["kn-ontology.evidence-anchors"] = EVIDENCE_ANCHORS_SCHEMA_ID
    schema_version: Literal["1.0.0"] = EVIDENCE_ANCHORS_SCHEMA_VERSION
    kind: Literal["evidence-anchors"] = "evidence-anchors"
    collection: str = Field(pattern=LOGICAL_ID_PATTERN)
    snapshot_id: str = Field(pattern=SNAPSHOT_ID_PATTERN)
    anchors: list[EvidenceAnchor]

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        keys = [row.reference_id for row in self.anchors]
        if keys != sorted(set(keys)):
            raise ValueError("anchors must have unique reference IDs in sorted order")
        return self
