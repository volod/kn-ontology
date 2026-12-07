"""The source-grounded ontology of one recovered book.

Every accepted concept, alias, and relationship names the printed text it came from: a span in a
projected corpus document, the ledger block and PDF page that span cites, and the vault note and
block anchor a reader opens. A proposal is what the evidence does not settle: an unresolved
reading, an ambiguous term, or an endpoint the book never defines. It stays in review and is never
part of the accepted concepts or relationships. Labels and definitions are the printed text; the
library writes no definition of its own.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.vocabulary import RedistributionClass

ONTOLOGY_SCHEMA_ID: Literal["kn-ontology.ontology"] = "kn-ontology.ontology"
ONTOLOGY_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
ONTOLOGY_KIND: Literal["book-ontology"] = "book-ontology"
CONCEPT_ID_PATTERN = r"^c-[0-9a-f]{16}$"
_SHA256 = r"^[0-9a-f]{64}$"

ConceptSource = Literal["glossary", "index"]
RelationKind = Literal["broader", "part-of", "related", "index-subentry"]
# `asserted` is a statement the book makes about its domain. `structural` is the book's own
# apparatus -- an index sub-entry -- and is never published as a domain statement.
RelationBasis = Literal["asserted", "structural"]
ProposalKind = Literal["concept", "definition", "alias", "relationship"]
ProposalReason = Literal[
    "unresolved-text",
    "ambiguous-term",
    "ambiguous-alias",
    "ungrounded-endpoint",
]


class ConceptAlias(StrictRow):
    """Another printed name of one concept, and where the book says so."""

    label: str = Field(min_length=1)
    method: str = Field(min_length=1)
    evidence: list[EvidenceSpan] = Field(min_length=1)


class IndexLocator(StrictRow):
    """One printed page an index line names for a concept, and the PDF page it maps to.

    `pdf_page` is null unless exactly one page of the scan carries the printed page: the scan
    lacks it, holds it twice, or no vault note prints its text. `fitted` marks a mapped page whose
    folio was not read but fixed by the read folios on both sides. `heading` is the index heading
    as printed, which may be an alias of the concept. `subentry` is the printed sub-entry the
    page sits under, or empty for the heading itself.
    """

    printed: str = Field(min_length=1)
    pdf_page: int | None = Field(default=None, ge=1)
    fitted: bool = False
    heading: str = Field(min_length=1)
    subentry: str = ""
    evidence: EvidenceSpan

    @model_validator(mode="after")
    def _fitted_is_mapped(self) -> Self:
        if self.fitted and self.pdf_page is None:
            raise ValueError("a fitted index locator needs its PDF page")
        return self


class GlossarySource(StrictRow):
    kind: Literal["glossary"]


class IndexSource(StrictRow):
    kind: Literal["index"]
    locators: list[IndexLocator] = Field(default_factory=list)


ConceptOrigin = Annotated[GlossarySource | IndexSource, Field(discriminator="kind")]


class Concept(StrictRow):
    """One accepted concept. `concept_id` is a function of the source checksum and `key`."""

    concept_id: str = Field(pattern=CONCEPT_ID_PATTERN)
    key: str = Field(min_length=1)
    label: str = Field(min_length=1)
    sense: int | None = Field(default=None, ge=1)
    sources: list[ConceptOrigin] = Field(min_length=1, max_length=2)
    definition: str | None = None
    aliases: list[ConceptAlias] = Field(default_factory=list)
    evidence: list[EvidenceSpan] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_sources(self) -> Self:
        if len({source.kind for source in self.sources}) != len(self.sources):
            raise ValueError("concept sources must have distinct kinds")
        return self

    @property
    def index_locators(self) -> list[IndexLocator]:
        return next(
            (source.locators for source in self.sources if isinstance(source, IndexSource)), []
        )


class Relationship(StrictRow):
    """One accepted relationship between two accepted concepts: subject `kind` object."""

    relationship_id: str = Field(pattern=r"^r-[0-9a-f]{16}$")
    kind: RelationKind
    basis: RelationBasis
    subject: str = Field(pattern=CONCEPT_ID_PATTERN)
    object: str = Field(pattern=CONCEPT_ID_PATTERN)
    method: str = Field(min_length=1)
    evidence: list[EvidenceSpan] = Field(min_length=1)

    @model_validator(mode="after")
    def _endpoints_differ(self) -> Self:
        if self.subject == self.object:
            raise ValueError("a relationship joins two different concepts")
        return self


class OntologyProposal(StrictRow):
    """What the evidence did not settle. `label` keeps the printed text, markers included."""

    proposal_id: str = Field(pattern=r"^q-[0-9a-f]{16}$")
    kind: ProposalKind
    reason: ProposalReason
    method: str = Field(min_length=1)
    label: str = Field(min_length=1)
    relation: RelationKind | None = None
    subject_label: str = ""
    object_label: str = ""
    candidates: list[str] = Field(default_factory=list)
    evidence: list[EvidenceSpan] = Field(min_length=1)


class BookOntology(ArtifactContract):
    """`ontology/ontology.json`: the accepted concepts and relationships, and the proposals."""

    schema_id: Literal["kn-ontology.ontology"] = ONTOLOGY_SCHEMA_ID
    schema_version: Literal["1.0.0"] = ONTOLOGY_SCHEMA_VERSION
    kind: Literal["book-ontology"] = ONTOLOGY_KIND
    source_sha256: str = Field(pattern=_SHA256)
    concepts: list[Concept] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    proposals: list[OntologyProposal] = Field(default_factory=list)
    # Absent inside a run; the knowledge package stamps the operator's declared class.
    licence: RedistributionClass | None = None

    @model_validator(mode="after")
    def _references_are_closed(self) -> Self:
        ids = [concept.concept_id for concept in self.concepts]
        if len(set(ids)) != len(ids):
            raise ValueError("concept ids must be unique")
        known = set(ids)
        for relation in self.relationships:
            if relation.subject not in known or relation.object not in known:
                raise ValueError("a relationship names a concept the ontology does not hold")
        for proposal in self.proposals:
            if any(candidate not in known for candidate in proposal.candidates):
                raise ValueError("a proposal names a concept the ontology does not hold")
        return self
