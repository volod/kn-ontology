"""Opt-in profiles, scoped coverage findings, and revision-pinned review records."""

from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator

from kn_ontology.contracts.base import SEMANTIC_VERSION_PATTERN, ArtifactContract, StrictRow
from kn_ontology.contracts.knowledge_map import MapEvidence
from kn_ontology.contracts.profiles import NAME_PATTERN, ProfileRef
from kn_ontology.contracts.snapshot import (
    LOGICAL_ID_PATTERN,
    SNAPSHOT_ID_PATTERN,
    Completeness,
)
from kn_ontology.contracts.statements import Qualifier, Value, instant
from kn_ontology.contracts.taxonomy import SHA256_PATTERN
from kn_ontology.keys import issue, key_pattern, version_digest

COVERAGE_PROFILE_SCHEMA_ID: Literal["kn-ontology.coverage-profile"] = "kn-ontology.coverage-profile"
COVERAGE_REPORT_SCHEMA_ID: Literal["kn-ontology.coverage-report"] = "kn-ontology.coverage-report"
COVERAGE_REVIEW_SCHEMA_ID: Literal["kn-ontology.coverage-review"] = "kn-ontology.coverage-review"
COVERAGE_PROFILE_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
# Reports and reviews carry keys of the 3.0.0 scheme; profiles hold none.
COVERAGE_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
FINDING_ID_PATTERN = key_pattern("cov")

type Name = Annotated[str, Field(pattern=NAME_PATTERN)]
type ObjectID = Annotated[str, Field(pattern=LOGICAL_ID_PATTERN)]
type NonEmpty = Annotated[str, Field(min_length=1)]
type Status = Literal[
    "covered",
    "missing",
    "weak",
    "conflicting",
    "unresolved-identity",
    "unknown-input",
    "out-of-scope",
]
type Disposition = Literal["verified", "dismissed", "deferred"]


class ConceptRule(StrictRow):
    kind: Literal["concept"]
    object_id: ObjectID


class RelationRule(StrictRow):
    kind: Literal["relation"]
    subject: ObjectID
    property: Name
    value: Value | None = None
    qualifiers: tuple[Qualifier, ...] = ()

    @field_validator("qualifiers")
    @classmethod
    def _unique(cls, values: tuple[Qualifier, ...]) -> tuple[Qualifier, ...]:
        if len({row.name for row in values}) != len(values):
            raise ValueError("relation criterion qualifier names must be unique")
        return tuple(sorted(values, key=lambda row: row.name))


class IdentityRule(StrictRow):
    kind: Literal["identity"]
    members: tuple[ObjectID, ...] = Field(min_length=2)

    @field_validator("members")
    @classmethod
    def _distinct(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(values)) != len(values):
            raise ValueError("identity criterion requires distinct members")
        return tuple(sorted(values))


class PassageRule(StrictRow):
    kind: Literal["passage"]
    query: NonEmpty

    @field_validator("query")
    @classmethod
    def _searchable(cls, value: str) -> str:
        if not any(char.isalnum() for char in value):
            raise ValueError("passage criterion requires a searchable phrase")
        return value


type Rule = Annotated[
    ConceptRule | RelationRule | IdentityRule | PassageRule, Field(discriminator="kind")
]


class Expectation(StrictRow):
    expectation_id: Name
    question: NonEmpty
    rationale: NonEmpty
    criterion: Rule
    required_tags: tuple[Name, ...] = ()
    relevance: int = Field(default=0, ge=0)

    @field_validator("required_tags")
    @classmethod
    def _tags(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(set(values)))


class CoverageProfile(ArtifactContract):
    schema_id: Literal["kn-ontology.coverage-profile"] = COVERAGE_PROFILE_SCHEMA_ID
    schema_version: Literal["1.0.0"] = COVERAGE_PROFILE_SCHEMA_VERSION
    namespace: Name
    version: str = Field(pattern=SEMANTIC_VERSION_PATTERN)
    domain: ProfileRef
    expectations: tuple[Expectation, ...] = Field(min_length=1)

    @field_validator("expectations")
    @classmethod
    def _ordered(cls, values: tuple[Expectation, ...]) -> tuple[Expectation, ...]:
        if len({row.expectation_id for row in values}) != len(values):
            raise ValueError("expectation IDs must be unique")
        return tuple(sorted(values, key=lambda row: row.expectation_id))


class CoverageScope(StrictRow):
    scope_id: ObjectID
    tags: tuple[Name, ...] = ()

    @field_validator("tags")
    @classmethod
    def _tags(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(set(values)))


class CoverageBasis(StrictRow):
    collection: ObjectID
    snapshot_id: str = Field(pattern=SNAPSHOT_ID_PATTERN)
    scope: CoverageScope
    declared_completeness: Completeness
    completeness: Completeness
    profile_digest: str = Field(pattern=SHA256_PATTERN)
    catalog_digest: str = Field(pattern=SHA256_PATTERN)


class Finding(StrictRow):
    expectation: Expectation
    status: Status
    reason: NonEmpty
    next_step: NonEmpty
    evidence: tuple[MapEvidence, ...] = ()
    record_ids: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def _check_evidence(self) -> Self:
        keys = [row.reference_id for row in self.evidence]
        if keys != sorted(set(keys)):
            raise ValueError("finding evidence IDs must be sorted and unique")
        if list(self.record_ids) != sorted(set(self.record_ids)):
            raise ValueError("finding record IDs must be sorted and unique")
        return self


class CoverageReport(ArtifactContract):
    schema_id: Literal["kn-ontology.coverage-report"] = COVERAGE_REPORT_SCHEMA_ID
    schema_version: Literal["2.0.0"] = COVERAGE_SCHEMA_VERSION
    basis: CoverageBasis
    findings: tuple[Finding, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique(self) -> Self:
        if len({row.expectation.expectation_id for row in self.findings}) != len(self.findings):
            raise ValueError("report contains duplicate expectations")
        return self


def finding_id(basis: CoverageBasis, finding: Finding) -> str:
    """Recipe `cov`: the snapshot, the expectation, and digests of the basis and finding."""
    return issue(
        "cov",
        {
            "snapshot": basis.snapshot_id,
            "expectation": finding.expectation.expectation_id,
            "basis": version_digest(basis.model_dump(mode="json")),
            "finding": version_digest(finding.model_dump(mode="json")),
        },
    )


class CoverageReview(ArtifactContract):
    schema_id: Literal["kn-ontology.coverage-review"] = COVERAGE_REVIEW_SCHEMA_ID
    schema_version: Literal["2.0.0"] = COVERAGE_SCHEMA_VERSION
    basis: CoverageBasis
    finding: Finding
    finding_id: str = Field(pattern=FINDING_ID_PATTERN)
    disposition: Disposition
    reviewer: NonEmpty
    reason: NonEmpty
    decided_at: str

    @model_validator(mode="after")
    def _check_review(self) -> Self:
        instant(self.decided_at)
        if self.finding_id != finding_id(self.basis, self.finding):
            raise ValueError("review finding ID differs from its basis")
        return self
