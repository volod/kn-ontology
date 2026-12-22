"""The source-grounded ontology of one recovered book.

Every accepted concept, alias, and relationship names the printed text it came from: a span in a
projected corpus document, the ledger block and PDF page that span cites, and the vault note and
block anchor a reader opens. A proposal is what the evidence does not settle: an unresolved
reading, an ambiguous term, or an endpoint the book never defines. It stays in review and is never
part of the accepted concepts or relationships. Labels and definitions are the printed text; the
library writes no definition of its own.
"""

from collections.abc import Mapping
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.vocabulary import RedistributionClass
from kn_ontology.keys import DIGEST_PATTERN, Identity, identify, key_pattern

ONTOLOGY_SCHEMA_ID: Literal["kn-ontology.ontology"] = "kn-ontology.ontology"
ONTOLOGY_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
ONTOLOGY_KIND: Literal["book-ontology"] = "book-ontology"
CONCEPT_ID_PATTERN = key_pattern("c")
RELATIONSHIP_ID_PATTERN = key_pattern("r", "related")
PROPOSAL_ID_PATTERN = key_pattern("q")
_SHA256 = DIGEST_PATTERN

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
    """One accepted concept, keyed by the source checksum, its label, and `sense_sha256`.

    `sense` numbers printed senses for display and `key` is the concept key with that number;
    neither identifies the concept. `sense_sha256` is the digest of the sense's own printed
    definition, so an inserted definition never moves an existing sense's key.
    """

    concept_id: str = Field(pattern=CONCEPT_ID_PATTERN)
    key: str = Field(min_length=1)
    label: str = Field(min_length=1)
    sense: int | None = Field(default=None, ge=1)
    sense_sha256: str = Field(pattern=_SHA256)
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

    relationship_id: str = Field(pattern=RELATIONSHIP_ID_PATTERN)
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
    """What the evidence did not settle. `label` keeps the printed text, markers included.

    `block` is the printed block of the claim's first evidence that keys the proposal.
    """

    proposal_id: str = Field(pattern=PROPOSAL_ID_PATTERN)
    block: str = Field(min_length=1)
    kind: ProposalKind
    reason: ProposalReason
    method: str = Field(min_length=1)
    label: str = Field(min_length=1)
    relation: RelationKind | None = None
    subject_label: str = ""
    object_label: str = ""
    candidates: list[Annotated[str, Field(pattern=CONCEPT_ID_PATTERN)]] = Field(
        default_factory=list
    )
    evidence: list[EvidenceSpan] = Field(min_length=1)


class BookOntology(ArtifactContract):
    """`ontology/ontology.json`: the accepted concepts and relationships, and the proposals."""

    schema_id: Literal["kn-ontology.ontology"] = ONTOLOGY_SCHEMA_ID
    schema_version: Literal["2.0.0"] = ONTOLOGY_SCHEMA_VERSION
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
        _check_keys(self)
        return self


def _check_keys(record: BookOntology) -> None:
    """Refuse any key that a fresh derivation of its identifying fields does not reproduce."""
    source = record.source_sha256
    for concept in record.concepts:
        found = concept_identity(source, concept.label, concept.sense_sha256)
        _same_key(found, concept.concept_id)
    for row in record.relationships:
        found = relationship_identity(source, row.kind, row.subject, row.object)
        _same_key(found, row.relationship_id)
    for proposal in record.proposals:
        _same_key(proposal_identity(source, proposal.model_dump()), proposal.proposal_id)


def _same_key(found: Identity, key: str) -> None:
    if found.text != key:
        raise ValueError(f"key {key} does not match its identifying fields")


def concept_identity(source_sha256: str, label: str, sense_sha256: str) -> Identity:
    """Recipe `c`: the source checksum, the printed label, and the sense digest."""
    return identify("c", {"source_sha256": source_sha256, "label": label, "sense": sense_sha256})


def relationship_identity(source_sha256: str, kind: str, subject: str, obj: str) -> Identity:
    """Recipe `r` for a directed relationship, or `related` for the symmetric set of ends."""
    if kind == "related":
        return identify("related", {"source_sha256": source_sha256, "ends": [subject, obj]})
    fields = {"source_sha256": source_sha256, "kind": kind, "subject": subject, "object": obj}
    return identify("r", fields)


# Each proposal record field that identifies the claim, and its member in recipe `q`.
PROPOSAL_MEMBERS = {
    "kind": "kind",
    "reason": "reason",
    "method": "method",
    "label": "label",
    "relation": "relation",
    "subject_label": "subject",
    "object_label": "object",
    "block": "block",
}


def proposal_identity(source_sha256: str, claim: Mapping[str, object]) -> Identity:
    """Recipe `q` of a proposal's fields: the claim and its printed block, never an offset."""
    fields = {member: claim.get(name) for name, member in PROPOSAL_MEMBERS.items()}
    return identify("q", {"source_sha256": source_sha256, **fields})
