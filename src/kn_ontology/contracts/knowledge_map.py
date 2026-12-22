"""A standalone, revision-pinned knowledge map with local graph and evidence links."""

from collections.abc import Iterable
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.anchors import (
    REFERENCE_ID_PATTERN,
    EvidenceReference,
    TextSelector,
    reference_id,
)
from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.graph import EdgeKind
from kn_ontology.contracts.passages import PASSAGE_ID_PATTERN
from kn_ontology.contracts.profiles import ProfileRef
from kn_ontology.contracts.snapshot import (
    LOGICAL_ID_PATTERN,
    SNAPSHOT_ID_PATTERN,
    Completeness,
)
from kn_ontology.contracts.statement_set import (
    ConflictFinding,
    ReviewDecision,
    ReviewedIdentity,
    ReviewedStatement,
)
from kn_ontology.keys import issue, key_pattern

KNOWLEDGE_MAP_SCHEMA_ID: Literal["kn-ontology.knowledge-map"] = "kn-ontology.knowledge-map"
KNOWLEDGE_MAP_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
NODE_ID_PATTERN = key_pattern("node")
EDGE_ID_PATTERN = key_pattern("edge")

type MapKind = Literal["topic", "source", "cross-source", "review"]
type MapEdgeKind = EdgeKind | Literal["review"]
type NodeKind = Literal[
    "concept", "member", "alignment", "literal", "source", "document", "section", "passage"
]


class FacetCount(StrictRow):
    facet: str
    value: str
    count: int = Field(ge=1)


class MapEvidence(StrictRow):
    reference_id: str = Field(pattern=REFERENCE_ID_PATTERN)
    passage_id: str = Field(pattern=PASSAGE_ID_PATTERN)
    reference: EvidenceReference
    citation: str | None = None

    @model_validator(mode="after")
    def _check_id(self) -> Self:
        if not isinstance(self.reference.selector, TextSelector):
            raise ValueError("map evidence must name a text passage")
        if self.reference_id != reference_id(self.reference):
            raise ValueError("map evidence ID differs from its reference")
        return self


class MapAlignment(StrictRow):
    reviewed: ReviewedIdentity
    decisions: tuple[ReviewDecision, ...] = ()

    @model_validator(mode="after")
    def _check_history(self) -> Self:
        _check_decisions(
            self.reviewed.identity.identity_id, self.reviewed.decisions, self.decisions
        )
        return self


class MapClaim(StrictRow):
    reviewed: ReviewedStatement
    decisions: tuple[ReviewDecision, ...] = ()

    @model_validator(mode="after")
    def _check_history(self) -> Self:
        _check_decisions(
            self.reviewed.statement.statement_id, self.reviewed.decisions, self.decisions
        )
        last = self.decisions[-1] if self.decisions else None
        state = "proposed" if last is None else last.verdict
        replacement = None if last is None else last.superseded_by
        if (self.reviewed.state, self.reviewed.superseded_by) != (state, replacement):
            raise ValueError("map statement state differs from its review history")
        return self


type EvidenceKeys = tuple[Annotated[str, Field(pattern=REFERENCE_ID_PATTERN)], ...]


class MapNode(StrictRow):
    node_id: str = Field(pattern=NODE_ID_PATTERN)
    kind: NodeKind
    label: str
    record_id: str
    evidence: EvidenceKeys = ()
    text: str | None = None
    alignment: MapAlignment | None = None


class MapEdge(StrictRow):
    edge_id: str = Field(pattern=EDGE_ID_PATTERN)
    kind: MapEdgeKind
    relation: str
    subject: str = Field(pattern=NODE_ID_PATTERN)
    object: str = Field(pattern=NODE_ID_PATTERN)
    evidence: EvidenceKeys = Field(min_length=1)
    claim: MapClaim | None = None


class KnowledgeMap(ArtifactContract):
    schema_id: Literal["kn-ontology.knowledge-map"] = KNOWLEDGE_MAP_SCHEMA_ID
    schema_version: Literal["2.0.0"] = KNOWLEDGE_MAP_SCHEMA_VERSION
    kind: MapKind
    collection: str = Field(pattern=LOGICAL_ID_PATTERN)
    snapshot_id: str = Field(pattern=SNAPSHOT_ID_PATTERN)
    profile: ProfileRef
    completeness: Completeness
    nodes: tuple[MapNode, ...]
    edges: tuple[MapEdge, ...]
    evidence: tuple[MapEvidence, ...]
    facets: tuple[FacetCount, ...]
    conflicts: tuple[ConflictFinding, ...] = ()

    @model_validator(mode="after")
    def _check_links(self) -> Self:
        nodes = _ordered_ids(row.node_id for row in self.nodes)
        evidence = _ordered_ids(row.reference_id for row in self.evidence)
        _ordered_ids(row.edge_id for row in self.edges)
        for row in self.nodes:
            _check_evidence(row.evidence, evidence)
        for edge in self.edges:
            if edge.subject not in nodes or edge.object not in nodes:
                raise ValueError("map edge names an absent node")
            _check_evidence(edge.evidence, evidence)
        self._check_claim_links()
        if self.kind != "review":
            self._check_accepted()
        return self

    def _check_claim_links(self) -> None:
        claims = {
            self._check_claim(row.claim, row.evidence): row.claim.reviewed
            for row in self.edges
            if row.claim is not None
        }
        if any(not set(row.statements) <= claims.keys() for row in self.conflicts):
            raise ValueError("map conflict names an absent statement")
        replacements = {row.superseded_by for row in claims.values() if row.superseded_by}
        if not replacements <= claims.keys():
            raise ValueError("map supersession names an absent statement")

    def _check_accepted(self) -> None:
        uncertain = (
            row
            for row in self.edges
            if row.kind == "review"
            or (row.claim is not None and row.claim.reviewed.state != "accepted")
        )
        alignments = (row.alignment for row in self.nodes if row.alignment is not None)
        if (
            self.conflicts
            or any(uncertain)
            or any(row.reviewed.state != "accepted" for row in alignments)
        ):
            raise ValueError("uncertain findings require a review map")

    def _check_claim(self, claim: MapClaim, evidence: tuple[str, ...]) -> str:
        statement = claim.reviewed.statement
        if self.profile != statement.profile:
            raise ValueError("map statement follows another profile")
        if evidence != tuple(reference_id(row) for row in statement.evidence):
            raise ValueError("map edge evidence differs from its statement")
        return statement.statement_id


def _check_decisions(target: str, keys: list[str], decisions: tuple[ReviewDecision, ...]) -> None:
    if [row.decision_id for row in decisions] != keys or any(
        row.target != target for row in decisions
    ):
        raise ValueError("map review history differs from its decisions")


def _ordered_ids(keys: Iterable[str]) -> set[str]:
    listed = list(keys)
    found = set(listed)
    if listed != sorted(found):
        raise ValueError("map IDs must be sorted and unique")
    return found


def _check_evidence(keys: tuple[str, ...], evidence: set[str]) -> None:
    if not _ordered_ids(keys) <= evidence:
        raise ValueError("map link names absent evidence")


def node_id(kind: NodeKind, *parts: str) -> str:
    """Recipe `node`: the role and logical identity, independent of view and ordering."""
    return issue("node", {"kind": kind, "parts": list(parts)})


def edge_id(relation: str, subject: str, target: str) -> str:
    """Recipe `edge` of a link between two nodes."""
    link = {"relation": relation, "subject": subject, "object": target}
    return issue("edge", {"basis": {"type": "link", "value": link}})


def claim_edge_id(statement_id: str) -> str:
    """Recipe `edge` of the projection of one statement."""
    return issue("edge", {"basis": {"type": "claim", "value": statement_id}})
