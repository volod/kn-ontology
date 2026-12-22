"""The published knowledge graph of one recovered book."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import (
    Concept,
    RelationKind,
)
from kn_ontology.contracts.structure import NodeLevel, ReferenceTarget
from kn_ontology.contracts.taxonomy import (
    MAPPING_ID_PATTERN,
    SHA256_PATTERN,
    MappingKind,
    ReferenceScheme,
)
from kn_ontology.contracts.term_candidates import TermType
from kn_ontology.contracts.vocabulary import RedistributionClass
from kn_ontology.keys import Identity, identify, key_pattern

GRAPH_SCHEMA_ID: Literal["kn-ontology.knowledge-graph"] = "kn-ontology.knowledge-graph"
GRAPH_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
TERM_NODE_PATTERN = key_pattern("c", "refc")
ENTITY_NODE_PATTERN = key_pattern("entity")
LANGUAGE_TAG = r"^[A-Za-z]+(?:-[A-Za-z0-9]+)*$"
EdgeKind = Literal["asserted", "structural", "mention", "mapped"]
EdgeRelation = (
    RelationKind | MappingKind | Literal["parent", "cross-reference", "index-locator", "mentions"]
)
_NodeRole = Literal["concept", "reference", "structure", "page", "entity"]
_RELATIONS: dict[EdgeRelation, tuple[EdgeKind, _NodeRole, tuple[_NodeRole, ...]]] = {
    "broader": ("asserted", "concept", ("concept",)),
    "part-of": ("asserted", "concept", ("concept",)),
    "related": ("asserted", "concept", ("concept",)),
    "index-subentry": ("structural", "concept", ("concept",)),
    "parent": ("structural", "structure", ("structure",)),
    "cross-reference": ("structural", "structure", ("structure", "page")),
    "index-locator": ("structural", "concept", ("page",)),
    "mentions": ("mention", "structure", ("concept", "entity")),
    "exactMatch": ("mapped", "concept", ("reference",)),
    "closeMatch": ("mapped", "concept", ("reference",)),
    "broadMatch": ("mapped", "concept", ("reference",)),
    "narrowMatch": ("mapped", "concept", ("reference",)),
    "relatedMatch": ("mapped", "concept", ("reference",)),
}


class NativeScheme(StrictRow):
    scheme_id: Literal["native"] = "native"
    verification: Literal["unverified"] = "unverified"
    language: str = Field(pattern=LANGUAGE_TAG)


class ReferenceConcept(StrictRow):
    """The endpoint named by an accepted mapping."""

    scheme: ReferenceScheme
    reference_id: str = Field(min_length=1)
    label: str = Field(min_length=1)


class ConceptNode(StrictRow):
    """A book concept under its concept key, or a reference concept under its `refc` key."""

    kind: Literal["concept"] = "concept"
    node_id: str = Field(pattern=TERM_NODE_PATTERN)
    concept: Concept | ReferenceConcept


class EntityNode(StrictRow):
    """A typed term with a printed expansion or definition."""

    kind: Literal["entity"] = "entity"
    node_id: str = Field(pattern=ENTITY_NODE_PATTERN)
    term_type: TermType
    label: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    evidence: list[EvidenceSpan] = Field(min_length=1)


class StructureNode(StrictRow):
    kind: Literal["structure"] = "structure"
    node_id: str = Field(min_length=1)
    structure_id: str = Field(min_length=1)
    level: NodeLevel
    label: str = Field(min_length=1)
    pdf_start: int = Field(ge=1)
    pdf_end: int = Field(ge=1)


class PageNode(StrictRow):
    kind: Literal["page"] = "page"
    node_id: str = Field(min_length=1)
    pdf_page: int = Field(ge=1)
    printed: str | None = None


GraphNode = Annotated[
    ConceptNode | EntityNode | StructureNode | PageNode, Field(discriminator="kind")
]


def _node_role(node: GraphNode) -> _NodeRole:
    if isinstance(node, ConceptNode) and isinstance(node.concept, ReferenceConcept):
        return "reference"
    return node.kind


class GraphEdge(StrictRow):
    kind: EdgeKind
    relation: EdgeRelation
    subject: str = Field(min_length=1)
    object: str = Field(min_length=1)
    evidence: list[EvidenceSpan] = Field(min_length=1)
    mapping_id: str | None = Field(default=None, pattern=MAPPING_ID_PATTERN)
    reference_target: ReferenceTarget | None = None

    @model_validator(mode="after")
    def _check_relation(self) -> Self:
        if self.kind != _RELATIONS[self.relation][0]:
            raise ValueError("edge relation does not match its kind")
        if (self.mapping_id is not None) != (self.kind == "mapped"):
            raise ValueError("only mapped edges carry a mapping ID")
        if (self.reference_target is not None) != (self.relation == "cross-reference"):
            raise ValueError("only printed cross-references carry a target span")
        return self


class BookKnowledgeGraph(ArtifactContract):
    """The accepted concepts and evidenced edges in ontology/graph.json."""

    schema_id: Literal["kn-ontology.knowledge-graph"] = GRAPH_SCHEMA_ID
    schema_version: Literal["2.0.0"] = GRAPH_SCHEMA_VERSION
    kind: Literal["book-knowledge-graph"] = "book-knowledge-graph"
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    scheme: NativeScheme
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    # Absent inside a run; the knowledge package stamps the operator's declared class.
    licence: RedistributionClass | None = None

    @model_validator(mode="after")
    def _check_endpoints(self) -> Self:
        known = {node.node_id: _node_role(node) for node in self.nodes}
        if len(known) != len(self.nodes):
            raise ValueError("graph node IDs must be unique")
        for node in self.nodes:
            expected = node_key(self.source_sha256, node)
            if expected is not None and expected != node.node_id:
                raise ValueError(f"node key {node.node_id} does not match its fields")
        for edge in self.edges:
            _, subject, objects = _RELATIONS[edge.relation]
            if known.get(edge.subject) != subject or known.get(edge.object) not in objects:
                raise ValueError("edge endpoints must exist with roles matching the relation")
        return self


def entity_identity(source_sha256: str, term_type: str, label: str, definition: str) -> Identity:
    """Recipe `entity`: a typed term of one source with the definition it prints."""
    fields = {"source_sha256": source_sha256, "term_type": term_type, "label": label}
    return identify("entity", {**fields, "definition": definition})


def reference_identity(scheme_id: str, reference_id: str) -> Identity:
    """Recipe `refc`: a reference scheme's concept by the scheme's own identifier."""
    return identify("refc", {"scheme_id": scheme_id, "reference_id": reference_id})


def node_key(source_sha256: str, node: GraphNode) -> str | None:
    """The key a term node must carry; None for a producer's structure and page nodes."""
    if isinstance(node, EntityNode):
        return entity_identity(source_sha256, node.term_type, node.label, node.definition).text
    if isinstance(node, ConceptNode) and isinstance(node.concept, ReferenceConcept):
        concept = node.concept
        return reference_identity(concept.scheme.scheme_id, concept.reference_id).text
    if isinstance(node, ConceptNode) and isinstance(node.concept, Concept):
        return node.concept.concept_id
    return None
