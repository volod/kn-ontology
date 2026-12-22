"""Reviewable mappings from source-grounded book concepts to pinned reference schemes."""

from collections.abc import Mapping
from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import CONCEPT_ID_PATTERN
from kn_ontology.contracts.vocabulary import RedistributionClass, VerificationState
from kn_ontology.keys import DIGEST_PATTERN, Identity, identify, key_pattern

TAXONOMY_SCHEMA_ID: Literal["kn-ontology.taxonomy-mappings"] = "kn-ontology.taxonomy-mappings"
TAXONOMY_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
SHA256_PATTERN = DIGEST_PATTERN
MAPPING_ID_PATTERN = key_pattern("m")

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
    """Mapping fields shared with the book review queue.

    `support_sha256` digests the exact supporting text a reviewer reads: both labels, the
    matched forms and contexts, and each evidence block's text. The float `score` never enters
    the key.
    """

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
    support_sha256: str = Field(pattern=SHA256_PATTERN)


class TaxonomyMapping(MappingFields):
    """One directional SKOS mapping from the book concept to the reference concept."""

    evidence: list[EvidenceSpan] = Field(min_length=1)
    state: MappingState = "proposed"


class BookTaxonomyMappings(ArtifactContract):
    """The complete current alignment, including the review state of each mapping."""

    schema_id: Literal["kn-ontology.taxonomy-mappings"] = TAXONOMY_SCHEMA_ID
    schema_version: Literal["2.0.0"] = TAXONOMY_SCHEMA_VERSION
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
        editions = {item.scheme_id: item for item in self.schemes}
        for item in self.mappings:
            if (
                mapping_identity(editions[item.scheme_id], item.model_dump()).text
                != item.mapping_id
            ):
                raise ValueError(f"mapping key {item.mapping_id} does not match its fields")
        return self


def mapping_identity(scheme: ReferenceScheme, row: Mapping[str, object]) -> Identity:
    """Recipe `m` of a mapping's fields: the concept, the pinned scheme edition, the target,
    and the support digest."""
    return identify(
        "m",
        {
            "concept": row["concept_id"],
            "scheme": scheme.model_dump(mode="json"),
            "reference_id": row["reference_id"],
            "kind": row["kind"],
            "method": row["method"],
            "support": row["support_sha256"],
        },
    )
