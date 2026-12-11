"""The default catalog and the outputs of the planted sources.

The planted pipeline runs both synthetic sources through assembly, candidates, reviewed taxonomy
alignment, the knowledge graph, SKOS, lexicon flags, every vault profile, and corpus grouping.
"""

import dataclasses
import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.catalog import FAMILIES, schema_exports
from kn_ontology.contracts.corpus_graph import CorpusBook
from kn_ontology.contracts.ontology import IndexLocator
from kn_ontology.contracts.taxonomy import MappingDecision
from kn_ontology.corpus.graph import (
    BookPublication,
    book_publication,
    corpus_graph_bytes,
    group_corpus,
)
from kn_ontology.graph.native import term_graph
from kn_ontology.graph.skos import skos_turtle
from kn_ontology.graph.terms import entity_nodes
from kn_ontology.layout import MAPPINGS_RELATIVE
from kn_ontology.lexicon.evidence import RecognitionText
from kn_ontology.lexicon.labels import lexicon_flags
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Claims
from kn_ontology.taxonomy.align import align
from kn_ontology.taxonomy.input import Scheme, load_scheme, read_scheme_input
from kn_ontology.testing import (
    MemoryEvidenceSource,
    planted_reference_scheme,
    planted_second_source,
    planted_source,
)
from kn_ontology.vault.metadata import OntologyProfile, concept_paths
from kn_ontology.vault.notes import add_mapping_notes, ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.taxonomy import VaultTaxonomy

FIXTURES = (("pulse", planted_source), ("thermal", planted_second_source))
SPAN_KEYS = frozenset({"doc_id", "char_start", "char_end"})
# The planted reference concept a reviewer accepts in both sources.
ACCEPTED_REFERENCE = "Sensor"


class Conventions:
    """Producer-neutral note names and page links for the planted vault."""

    home_note = "Home.md"

    def slug(self, text: str) -> str:
        return re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")

    def shown(self, text: str) -> str:
        return text

    def page_label(self, pdf_page: int) -> str:
        return str(pdf_page)

    def index_place(self, locator: IndexLocator, up: str) -> str:
        return f"{up}page {locator.printed}"


def catalog() -> dict[str, object]:
    """The default family order and selection, and the digest of each exported schema."""
    families = [
        {
            "schema_id": row.schema_id,
            "version": row.version,
            "description": row.description,
            "model": f"{row.model.__module__}.{row.model.__qualname__}",
        }
        for row in FAMILIES
    ]
    exports = {path: digest(payload) for path, payload in schema_exports().items()}
    return {"families": families, "default_exports": exports}


def outputs() -> dict[str, object]:
    """Concept IDs, evidence locators, and output digests of the planted sources."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        scheme = load_scheme(read_scheme_input(planted_reference_scheme(root)), root)
    found: dict[str, object] = {}
    publications: list[BookPublication] = []
    for slug, fixture in FIXTURES:
        found[slug], publication = _book(slug, *fixture(), scheme)
        publications.append(publication)
    found["corpus"] = {"corpus-graph": digest(corpus_graph_bytes(group_corpus(publications)))}
    return found


def _book(
    slug: str, source: MemoryEvidenceSource, claims: Claims, scheme: Scheme
) -> tuple[dict[str, object], BookPublication]:
    conventions = Conventions()
    ontology = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    proposed = align(source, ontology, candidates, [scheme], {})
    verdicts: dict[str, MappingDecision] = {
        row.mapping_id: "accepted"
        for row in proposed.mappings
        if row.reference_label == ACCEPTED_REFERENCE
    }
    reviewed = align(source, ontology, candidates, [scheme], verdicts)
    graph = term_graph(source, ontology, candidates, reviewed)
    flags = lexicon_flags(RecognitionText(source), ontology, candidates, reviewed)
    records = {
        "ontology": ontology,
        "term-candidates": candidates,
        "taxonomy-proposed": proposed,
        "taxonomy-reviewed": reviewed,
        "knowledge-graph": graph,
        "lexicon-flags": list(flags),
    }
    digests = {name: digest(canonical_bytes(_jsonable(value))) for name, value in records.items()}
    digests["skos"] = digest(skos_turtle(graph).encode("utf-8"))
    entities = list(entity_nodes(source, candidates))
    title = slug.title()
    vault: dict[str, dict[str, str]] = {}
    for profile in OntologyProfile:
        notes = ontology_notes(ontology, title, candidates, conventions, conventions)
        add_mapping_notes(
            notes, ontology.concepts, reviewed, MAPPINGS_RELATIVE, conventions, conventions
        )
        taxonomy = VaultTaxonomy(
            reviewed, concept_paths(ontology.concepts, conventions), conventions
        )
        assets = apply_profile(profile, notes, ontology, taxonomy, title, entities)
        files = {path: text.encode("utf-8") for path, text in notes.items()} | assets
        vault[profile.value] = {path: digest(files[path]) for path in sorted(files)}
    summary = {
        "concept-ids": {row.concept_id: row.label for row in ontology.concepts},
        "evidence-locators": evidence_locators(_jsonable(ontology)),
        "digests": digests,
        "vault": vault,
    }
    book = CorpusBook(slug=slug, source_sha256=ontology.source_sha256)
    return summary, book_publication(book, ontology, reviewed, conventions, slug)


def evidence_locators(value: object, path: str = "") -> dict[str, str]:
    """Each evidence span in a dumped record, keyed by its JSON path."""
    if isinstance(value, list):
        return _merged(
            evidence_locators(item, f"{path}[{index}]") for index, item in enumerate(value)
        )
    if not isinstance(value, dict):
        return {}
    if value.keys() >= SPAN_KEYS:
        return {path: _span(value)}
    prefix = f"{path}." if path else ""
    return _merged(evidence_locators(item, prefix + key) for key, item in value.items())


def _merged(rows: Iterable[dict[str, str]]) -> dict[str, str]:
    return {key: text for row in rows for key, text in row.items()}


def _span(value: dict[str, Any]) -> str:
    places = [_place(row) for row in value.get("locators", [])]
    span = f"{value['doc_id']}[{value['char_start']}:{value['char_end']}]"
    return " ".join([span, str(value.get("role", "")), *places])


def _place(locator: dict[str, object]) -> str:
    if locator.get("kind") == "page":
        return f"page={locator['page']}#{locator['block_id']}"
    return f"note={locator['file']}#{locator['anchor']}"


def _jsonable(value: object) -> object:
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    dump = getattr(value, "model_dump", None)
    if dump is not None:
        return dump(mode="json")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {row.name: _jsonable(getattr(value, row.name)) for row in dataclasses.fields(value)}
    return value


def canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()
