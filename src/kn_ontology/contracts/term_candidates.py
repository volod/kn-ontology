"""Printed term and entity proposals with exact resolved-text evidence."""

from typing import Literal

from pydantic import Field

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan

TERM_CANDIDATES_SCHEMA_ID: Literal["kn-ontology.term-candidates"] = "kn-ontology.term-candidates"

TermType = Literal[
    "concept",
    "parameter",
    "unit",
    "symbol",
    "acronym",
    "organization",
    "mission",
    "spacecraft",
    "system",
    "standard",
]


class TermCandidate(StrictRow):
    """One printed occurrence proposed by the method on its evidence span."""

    label: str = Field(min_length=1)
    term_type: TermType
    evidence: EvidenceSpan
    support: list[EvidenceSpan] = Field(default_factory=list)


class BookTermCandidates(ArtifactContract):
    """`ontology/term-candidates.json`, including the enabled subset of the closed type set."""

    schema_id: Literal["kn-ontology.term-candidates"] = TERM_CANDIDATES_SCHEMA_ID
    schema_version: Literal["1.0.0"] = "1.0.0"
    kind: Literal["book-term-candidates"] = "book-term-candidates"
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    enabled_types: list[TermType]
    candidates: list[TermCandidate]
