"""Cross-book graph memberships, with a separate evidence trail for each book."""

from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import CONCEPT_ID_PATTERN
from kn_ontology.contracts.taxonomy import (
    MAPPING_ID_PATTERN,
    SHA256_PATTERN,
    MappingKind,
)

CORPUS_GRAPH_SCHEMA_ID: Literal["kn-ontology.corpus-graph"] = "kn-ontology.corpus-graph"
BOOK_SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
HUB_ID_PATTERN = r"^(?:reference-[0-9a-f]{64}|review-[a-z0-9]+(?:-[a-z0-9]+)*)$"


class CorpusBook(StrictRow):
    slug: str = Field(pattern=BOOK_SLUG_PATTERN)
    source_sha256: str = Field(pattern=SHA256_PATTERN)


class BookConcept(StrictRow):
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    concept_id: str = Field(pattern=CONCEPT_ID_PATTERN)


class CorpusDecision(StrictRow):
    """An operator-supplied, explicit decision to display these concepts together."""

    decision_id: str = Field(pattern=BOOK_SLUG_PATTERN)
    label: str = Field(min_length=1)
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    members: list[BookConcept] = Field(min_length=2)

    @model_validator(mode="after")
    def _check_members(self) -> Self:
        keys = {(row.source_sha256, row.concept_id) for row in self.members}
        if len(keys) != len(self.members) or len({sha for sha, _ in keys}) < 2:
            raise ValueError("reviewed membership must name distinct concepts across books")
        return self


class CorpusReference(StrictRow):
    scheme_id: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    edition: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)
    reference_id: str = Field(min_length=1)


class CorpusMembership(BookConcept):
    """The source note path and evidence are relative to this member's book folder."""

    label: str = Field(min_length=1)
    note: str = Field(pattern=r"^concepts/[a-z0-9-]+\.md$")
    evidence: list[EvidenceSpan] = Field(min_length=1)
    mapping_id: str | None = Field(default=None, pattern=MAPPING_ID_PATTERN)
    relation: MappingKind | None = None

    @model_validator(mode="after")
    def _check_mapping(self) -> Self:
        if (self.mapping_id is None) != (self.relation is None):
            raise ValueError("mapping ID and relation must appear together")
        return self


class CorpusHub(StrictRow):
    hub_id: str = Field(pattern=HUB_ID_PATTERN)
    label: str = Field(min_length=1)
    reference: CorpusReference | None = None
    decision: CorpusDecision | None = None
    members: list[CorpusMembership] = Field(min_length=2)

    @model_validator(mode="after")
    def _check_basis(self) -> Self:
        if len({row.source_sha256 for row in self.members}) < 2:
            raise ValueError("a corpus hub must span distinct source books")
        if self.reference is not None and self.decision is None:
            if not self.hub_id.startswith("reference-") or any(
                row.mapping_id is None for row in self.members
            ):
                raise ValueError("reference hubs require accepted mapping memberships")
            return self
        if self.decision is None or self.reference is not None:
            raise ValueError("a corpus hub requires exactly one grouping basis")
        decided = {(row.source_sha256, row.concept_id) for row in self.decision.members}
        shown = {(row.source_sha256, row.concept_id) for row in self.members}
        if (
            self.hub_id != f"review-{self.decision.decision_id}"
            or self.label != self.decision.label
            or decided != shown
            or len(shown) != len(self.members)
            or any(row.mapping_id is not None for row in self.members)
        ):
            raise ValueError("reviewed hub memberships must match the decision")
        return self


class CorpusKnowledgeGraph(ArtifactContract):
    schema_id: Literal["kn-ontology.corpus-graph"] = CORPUS_GRAPH_SCHEMA_ID
    schema_version: Literal["1.0.0"] = "1.0.0"
    kind: Literal["corpus-knowledge-graph"] = "corpus-knowledge-graph"
    books: list[CorpusBook] = Field(min_length=2)
    hubs: list[CorpusHub]

    @model_validator(mode="after")
    def _check_keys(self) -> Self:
        books = {book.source_sha256 for book in self.books}
        if len(books) != len(self.books) or len({book.slug for book in self.books}) != len(books):
            raise ValueError("corpus requires distinct source books and unique book slugs")
        if len({hub.hub_id for hub in self.hubs}) != len(self.hubs):
            raise ValueError("corpus hub IDs must be unique")
        for hub in self.hubs:
            if any(row.source_sha256 not in books for row in hub.members):
                raise ValueError("corpus hub names a book outside the corpus")
        return self
