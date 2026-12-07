"""The ontology library's five published record families."""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from pydantic import BaseModel

from kn_ontology.contracts.corpus_graph import (
    CORPUS_GRAPH_SCHEMA_ID,
    CorpusKnowledgeGraph,
)
from kn_ontology.contracts.graph import (
    GRAPH_SCHEMA_ID,
    GRAPH_SCHEMA_VERSION,
    BookKnowledgeGraph,
)
from kn_ontology.contracts.ontology import (
    ONTOLOGY_SCHEMA_ID,
    ONTOLOGY_SCHEMA_VERSION,
    BookOntology,
)
from kn_ontology.contracts.taxonomy import TAXONOMY_SCHEMA_ID, BookTaxonomyMappings
from kn_ontology.contracts.term_candidates import (
    TERM_CANDIDATES_SCHEMA_ID,
    BookTermCandidates,
)

CURRENT_VERSION = "1.0.0"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"


@dataclass(frozen=True)
class ContractFamily:
    """One registered family: its identity, its current model, and what it holds."""

    schema_id: str
    description: str
    model: type[BaseModel]
    version: str = CURRENT_VERSION


FAMILIES: tuple[ContractFamily, ...] = (
    ContractFamily(
        CORPUS_GRAPH_SCHEMA_ID,
        "Shared reference and reviewer groups with evidence from recovered books.",
        CorpusKnowledgeGraph,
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
    ),
    ContractFamily(
        TERM_CANDIDATES_SCHEMA_ID,
        "Typed term and entity proposals with resolved-text evidence from one book.",
        BookTermCandidates,
    ),
)


def schema_relative_path(found: ContractFamily) -> str:
    return f"{found.schema_id}/{found.version}.schema.json"


def json_schema(found: ContractFamily) -> dict[str, object]:
    """The validation JSON Schema of one family, with its dialect and stable id."""
    schema = found.model.model_json_schema(mode="validation")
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
    """The published schema bytes keyed by their path under schemas/."""
    return {
        schema_relative_path(family): json_bytes(json_schema(family))
        for family in sorted(families, key=lambda item: item.schema_id)
    }
