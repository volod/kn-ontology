"""Reviewable mappings from source-grounded book concepts to pinned reference schemes."""

from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import CONCEPT_ID_PATTERN
from kn_ontology.contracts.vocabulary import RedistributionClass, VerificationState

TAXONOMY_SCHEMA_ID: Literal["kn-ontology.taxonomy-mappings"] = "kn-ontology.taxonomy-mappings"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
MAPPING_ID_PATTERN = r"^m-[0-9a-f]{64}$"

MappingKind = Literal["exactMatch", "closeMatch", "broadMatch", "narrowMatch", "relatedMatch"]
MappingState = Literal["proposed", "accepted", "rejected"]
MappingDecision = Literal["accepted", "rejected"]


class ReferenceScheme(StrictRow):
    """Operator-supplied publication identity and the digest of the input file."""

    scheme_id: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    edition: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)
    verification: VerificationState


class MappingFields(StrictRow):
    """Mapping fields shared with the book review queue."""

    mapping_id: str = Field(pattern=MAPPING_ID_PATTERN)
    concept_id: str = Field(pattern=CONCEPT_ID_PATTERN)
    book_label: str = Field(min_length=1)
    scheme_id: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)
    reference_label: str = Field(min_length=1)
    kind: MappingKind
    method: str = Field(min_length=1)
    score: float = Field(ge=0, le=1)
    book_match: str = Field(min_length=1)
    reference_match: str = Field(min_length=1)
    book_context: str = ""
    reference_context: str = ""


class TaxonomyMapping(MappingFields):
    """One directional SKOS mapping from the book concept to the reference concept."""

    evidence: list[EvidenceSpan] = Field(min_length=1)
    state: MappingState = "proposed"


class BookTaxonomyMappings(ArtifactContract):
    """The complete current alignment, including the review state of each mapping."""

    schema_id: Literal["kn-ontology.taxonomy-mappings"] = TAXONOMY_SCHEMA_ID
    schema_version: Literal["1.0.0"] = "1.0.0"
    kind: Literal["book-taxonomy-mappings"] = "book-taxonomy-mappings"
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    schemes: list[ReferenceScheme]
    mappings: list[TaxonomyMapping]
    # Absent inside a run; the knowledge package stamps the operator's declared class.
    licence: RedistributionClass | None = None

    @model_validator(mode="after")
    def _check_keys(self) -> Self:
        schemes = {item.scheme_id for item in self.schemes}
        if len(schemes) != len(self.schemes):
            raise ValueError("reference scheme IDs must be unique")
        if len({item.mapping_id for item in self.mappings}) != len(self.mappings):
            raise ValueError("taxonomy mapping IDs must be unique")
        if any(item.scheme_id not in schemes for item in self.mappings):
            raise ValueError("taxonomy mapping names an absent reference scheme")
        return self
