"""The source-partitioned passage catalog and its producer input rows."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.anchors import EvidenceReference, TextSelector
from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.snapshot import (
    ARTIFACT_PATH_PATTERN,
    LOGICAL_ID_PATTERN,
    REVISION_ID_PATTERN,
    SNAPSHOT_ID_PATTERN,
    Completeness,
    ProvenanceEntry,
)
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.keys import issue, key_pattern, text_digest

PASSAGE_CATALOG_SCHEMA_ID: Literal["kn-ontology.passage-catalog"] = "kn-ontology.passage-catalog"
PASSAGE_CATALOG_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"

type PassageCode = Literal[
    "scope-partial",
    "missing-input",
    "missing-source",
    "stale-revision",
    "unrefreshed",
    "unknown-artifact",
    "artifact-integrity",
    "undecodable",
    "out-of-range",
]

_NonEmpty = Annotated[str, Field(min_length=1)]


class PassageAlias(StrictRow):
    """An admitted producer-supplied search form with its own language and provenance."""

    label: _NonEmpty
    language: _NonEmpty
    normalization: ProvenanceEntry


class PassageLocation(StrictRow):
    """Stable keys and order assigned by the producer within a source."""

    document_id: _NonEmpty
    section_path: tuple[_NonEmpty, ...] = ()
    key: _NonEmpty
    ordinal: int = Field(ge=0)
    language: _NonEmpty
    aliases: tuple[PassageAlias, ...] = ()


class PassageSpec(PassageLocation):
    """The admitted portion of a recorded artifact that a producer wants to index."""

    artifact: str = Field(pattern=ARTIFACT_PATH_PATTERN)
    selector: TextSelector


class SourcePassages(StrictRow):
    """The admitted specifications for one source, bound to the selected revision."""

    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    revision_id: str | None = Field(default=None, pattern=REVISION_ID_PATTERN)
    passages: tuple[PassageSpec, ...] = ()

    @model_validator(mode="after")
    def _check_input(self) -> Self:
        if self.revision_id is None and self.passages:
            raise ValueError("passage spans need a pinned source revision")
        if len({(row.document_id, row.key) for row in self.passages}) != len(self.passages):
            raise ValueError("duplicate passage keys within a document")
        if len({row.ordinal for row in self.passages}) != len(self.passages):
            raise ValueError("duplicate passage ordinals within a source")
        return self


PASSAGE_ID_PATTERN = key_pattern("pass")
PASSAGE_REVISION_ID_PATTERN = key_pattern("prev")


def passage_id(source_id: str, document_id: str, key: str) -> str:
    """Recipe `pass`: the producer's passage key within its source and document."""
    return issue("pass", {"source_id": source_id, "document_id": document_id, "key": key})


def passage_revision_id(identifier: str, text: str) -> str:
    """Recipe `prev`: the original passage text, by its digest, at a logical passage."""
    return issue("prev", {"passage": identifier, "text": text_digest(text)})


class Passage(PassageLocation):
    """Exact source text and its evidence reference, with searchable metadata."""

    passage_id: str = Field(pattern=PASSAGE_ID_PATTERN)
    passage_revision_id: str = Field(pattern=PASSAGE_REVISION_ID_PATTERN)
    reference: EvidenceReference
    text: _NonEmpty

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        selector = self.reference.selector
        if not isinstance(selector, TextSelector):
            raise ValueError("a passage needs a text reference")
        if len(self.text) != selector.char_end - selector.char_start:
            raise ValueError("passage length differs from its selector")
        if self.passage_id != passage_id(self.reference.source_id, self.document_id, self.key):
            raise ValueError("passage ID differs from its source, document, and key")
        if self.passage_revision_id != passage_revision_id(self.passage_id, self.text):
            raise ValueError("passage revision ID differs from its text")
        return self


class PassagePartition(StrictRow):
    """The searchable portion of one source revision and its canonical input digest."""

    source_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    revision_id: str = Field(pattern=REVISION_ID_PATTERN)
    input_sha256: str = Field(pattern=SHA256_PATTERN)
    passages: tuple[Passage, ...]

    @model_validator(mode="after")
    def _check_partition(self) -> Self:
        ordinals = [row.ordinal for row in self.passages]
        if ordinals != sorted(set(ordinals)):
            raise ValueError("partition passages must have distinct ordinals in source order")
        if len({row.passage_id for row in self.passages}) != len(self.passages):
            raise ValueError("partition has duplicate passage IDs")
        for row in self.passages:
            if (row.reference.source_id, row.reference.revision_id) != (
                self.source_id,
                self.revision_id,
            ):
                raise ValueError("passage reference differs from its partition revision")
        return self


class PassageDiagnostic(StrictRow):
    """An input gap in the producer's admitted scope."""

    code: PassageCode
    source_id: str | None = Field(default=None, pattern=LOGICAL_ID_PATTERN)
    passage_id: str | None = Field(default=None, pattern=PASSAGE_ID_PATTERN)
    language: _NonEmpty | None = None


class PassageCatalog(ArtifactContract):
    """Replayable passage partitions on one snapshot and within one supplied audience scope."""

    schema_id: Literal["kn-ontology.passage-catalog"] = PASSAGE_CATALOG_SCHEMA_ID
    schema_version: Literal["2.0.0"] = PASSAGE_CATALOG_SCHEMA_VERSION
    kind: Literal["passage-catalog"] = "passage-catalog"
    collection: str = Field(pattern=LOGICAL_ID_PATTERN)
    snapshot_id: str = Field(pattern=SNAPSHOT_ID_PATTERN)
    declared_completeness: Completeness
    partitions: tuple[PassagePartition, ...]
    diagnostics: tuple[PassageDiagnostic, ...]

    def passages(self) -> list[Passage]:
        """Every passage, partition by partition in source order."""
        return [row for partition in self.partitions for row in partition.passages]

    @model_validator(mode="after")
    def _check_sources(self) -> Self:
        sources = [row.source_id for row in self.partitions]
        if sources != sorted(set(sources)):
            raise ValueError("catalog partitions must have distinct source IDs in sorted order")
        keys = [row.passage_id for row in self.passages()]
        if len(set(keys)) != len(keys):
            raise ValueError("catalog passages must have distinct passage IDs")
        return self
