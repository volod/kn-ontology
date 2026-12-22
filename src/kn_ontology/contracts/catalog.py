"""The ontology library's published record families.

`FAMILIES` is the released binding: its order, members, and `schema_exports()` default selection
stay fixed so a consumer that composes its catalog from it sees the same five schemas. Later
record families join `EXTENSION_FAMILIES` with their own schema IDs or versions, and a consumer
selects them explicitly, for example ``schema_exports(FAMILIES + EXTENSION_FAMILIES)``.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from kn_ontology.contracts.anchors import (
    EVIDENCE_ANCHORS_SCHEMA_ID,
    EVIDENCE_ANCHORS_SCHEMA_VERSION,
    EvidenceAnchors,
)
from kn_ontology.contracts.corpus_graph import (
    CORPUS_GRAPH_SCHEMA_ID,
    CORPUS_GRAPH_SCHEMA_VERSION,
    CorpusKnowledgeGraph,
)
from kn_ontology.contracts.coverage import (
    COVERAGE_PROFILE_SCHEMA_ID,
    COVERAGE_PROFILE_SCHEMA_VERSION,
    COVERAGE_REPORT_SCHEMA_ID,
    COVERAGE_REVIEW_SCHEMA_ID,
    COVERAGE_SCHEMA_VERSION,
    CoverageProfile,
    CoverageReport,
    CoverageReview,
)
from kn_ontology.contracts.graph import (
    GRAPH_SCHEMA_ID,
    GRAPH_SCHEMA_VERSION,
    BookKnowledgeGraph,
)
from kn_ontology.contracts.key_registry import ARCHIVE_VERSION, Registry, narrow_schema
from kn_ontology.contracts.key_registry import SCHEMA_ID as KEY_REGISTRY_SCHEMA_ID
from kn_ontology.contracts.knowledge_map import (
    KNOWLEDGE_MAP_SCHEMA_ID,
    KNOWLEDGE_MAP_SCHEMA_VERSION,
    KnowledgeMap,
)
from kn_ontology.contracts.ontology import (
    ONTOLOGY_SCHEMA_ID,
    ONTOLOGY_SCHEMA_VERSION,
    BookOntology,
)
from kn_ontology.contracts.passages import (
    PASSAGE_CATALOG_SCHEMA_ID,
    PASSAGE_CATALOG_SCHEMA_VERSION,
    PassageCatalog,
)
from kn_ontology.contracts.profiles import (
    DOMAIN_PROFILE_SCHEMA_ID,
    DOMAIN_PROFILE_SCHEMA_VERSION,
    DomainProfile,
)
from kn_ontology.contracts.snapshot import (
    SOURCE_SNAPSHOT_SCHEMA_ID,
    SOURCE_SNAPSHOT_SCHEMA_VERSION,
    SourceSnapshot,
)
from kn_ontology.contracts.statement_set import (
    STATEMENTS_SCHEMA_ID,
    STATEMENTS_SCHEMA_VERSION,
    StatementSet,
)
from kn_ontology.contracts.taxonomy import (
    TAXONOMY_SCHEMA_ID,
    TAXONOMY_SCHEMA_VERSION,
    BookTaxonomyMappings,
)
from kn_ontology.contracts.term_candidates import (
    TERM_CANDIDATES_SCHEMA_ID,
    BookTermCandidates,
)

CURRENT_VERSION = "1.0.0"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"


@dataclass(frozen=True)
class ContractFamily:
    """One registered family: its identity, its current model, and what it holds.

    ``narrow`` restricts the generated schema to ``version`` where one model reads several.
    """

    schema_id: str
    description: str
    model: type[BaseModel]
    version: str = CURRENT_VERSION
    narrow: Callable[[dict[str, Any], str], None] | None = None


FAMILIES: tuple[ContractFamily, ...] = (
    ContractFamily(
        CORPUS_GRAPH_SCHEMA_ID,
        "Shared reference and reviewer groups with evidence from recovered books.",
        CorpusKnowledgeGraph,
        CORPUS_GRAPH_SCHEMA_VERSION,
    ),
    ContractFamily(
        GRAPH_SCHEMA_ID,
        "Evidenced nodes and edges for one book.",
        BookKnowledgeGraph,
        GRAPH_SCHEMA_VERSION,
    ),
    ContractFamily(
        ONTOLOGY_SCHEMA_ID,
        "Source-grounded concepts, aliases, relationships, and review proposals of one book.",
        BookOntology,
        ONTOLOGY_SCHEMA_VERSION,
    ),
    ContractFamily(
        TAXONOMY_SCHEMA_ID,
        "Evidence-scoped SKOS mapping proposals and reviewer verdicts for one book.",
        BookTaxonomyMappings,
        TAXONOMY_SCHEMA_VERSION,
    ),
    ContractFamily(
        TERM_CANDIDATES_SCHEMA_ID,
        "Typed term and entity proposals with resolved-text evidence from one book.",
        BookTermCandidates,
    ),
)


# Separately versioned families a consumer opts into; never part of the default selection.
EXTENSION_FAMILIES: tuple[ContractFamily, ...] = (
    ContractFamily(
        SOURCE_SNAPSHOT_SCHEMA_ID,
        "Immutable source revisions, artifact digests, provenance, and changes of one collection.",
        SourceSnapshot,
        SOURCE_SNAPSHOT_SCHEMA_VERSION,
    ),
    ContractFamily(
        EVIDENCE_ANCHORS_SCHEMA_ID,
        "Admitted evidence that versioned text, media, and record references resolved to.",
        EvidenceAnchors,
        EVIDENCE_ANCHORS_SCHEMA_VERSION,
    ),
    ContractFamily(
        DOMAIN_PROFILE_SCHEMA_ID,
        "A versioned producer profile: object, property, and qualifier types and constraints.",
        DomainProfile,
        DOMAIN_PROFILE_SCHEMA_VERSION,
    ),
    ContractFamily(
        STATEMENTS_SCHEMA_ID,
        "Typed, qualified statements with evidence, review decisions, identities, and conflicts.",
        StatementSet,
        STATEMENTS_SCHEMA_VERSION,
    ),
    ContractFamily(
        PASSAGE_CATALOG_SCHEMA_ID,
        "Admitted source passages with original text, aliases, provenance, and evidence references.",
        PassageCatalog,
        PASSAGE_CATALOG_SCHEMA_VERSION,
    ),
    ContractFamily(
        KNOWLEDGE_MAP_SCHEMA_ID,
        "Scoped graph projections with local evidence links, facet counts, and review history.",
        KnowledgeMap,
        KNOWLEDGE_MAP_SCHEMA_VERSION,
    ),
    ContractFamily(
        COVERAGE_PROFILE_SCHEMA_ID,
        "Scoped coverage expectations.",
        CoverageProfile,
        COVERAGE_PROFILE_SCHEMA_VERSION,
    ),
    ContractFamily(
        COVERAGE_REPORT_SCHEMA_ID,
        "Evidence and findings for one coverage evaluation.",
        CoverageReport,
        COVERAGE_SCHEMA_VERSION,
    ),
    ContractFamily(
        COVERAGE_REVIEW_SCHEMA_ID,
        "Adjudication pinned to an original coverage finding.",
        CoverageReview,
        COVERAGE_SCHEMA_VERSION,
    ),
    ContractFamily(
        KEY_REGISTRY_SCHEMA_ID,
        "Key recipes, allocation history and conformance vectors.",
        Registry,
        narrow=narrow_schema,
    ),
    ContractFamily(
        KEY_REGISTRY_SCHEMA_ID,
        "Key registry whose recipes also hold archive identities.",
        Registry,
        ARCHIVE_VERSION,
        narrow_schema,
    ),
)


def published_families() -> tuple[ContractFamily, ...]:
    """Every family whose schema the repository commits: the released ones, then extensions."""
    return FAMILIES + EXTENSION_FAMILIES


def schema_relative_path(found: ContractFamily) -> str:
    return f"{found.schema_id}/{found.version}.schema.json"


def json_schema(found: ContractFamily) -> dict[str, object]:
    """The validation JSON Schema of one family, with its dialect and stable id."""
    schema = found.model.model_json_schema(mode="validation")
    if found.narrow is not None:
        found.narrow(schema, found.version)
    schema["$schema"] = SCHEMA_DIALECT
    schema["$id"] = schema_urn(found.schema_id, found.version)
    return schema


def schema_urn(schema_id: str, version: str) -> str:
    """The stable URN in the namespace of the schema ID's first segment."""
    namespace = schema_id.split(".", 1)[0]
    return f"urn:{namespace}:artifact-contract:{schema_id}:{version}"


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def schema_exports(families: Iterable[ContractFamily] = FAMILIES) -> dict[str, bytes]:
    """The published schema bytes keyed by their path under schemas/.

    Two families with one schema ID and version are refused, so an extension can never replace
    the bytes of a released schema.
    """
    exports: dict[str, bytes] = {}
    for family in sorted(families, key=lambda item: (item.schema_id, item.version)):
        path = schema_relative_path(family)
        if path in exports:
            raise ValueError(f"two contract families export {path}")
        exports[path] = json_bytes(json_schema(family))
    return exports
