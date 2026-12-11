"""The planted source's vault in every profile: file digests and validator findings.

Each profile renders to a temporary folder with its source notes, records, and, for
open-ontologies, the SKOS Turtle. The validator then reads it with every source anchor present,
with none, and under another book name, so the capture also pins which notes the validator checks
and what it reports.
"""

import re
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from kn_ontology.contracts.graph import EntityNode
from kn_ontology.contracts.ontology import BookOntology, IndexLocator
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings
from kn_ontology.contracts.term_candidates import BookTermCandidates
from kn_ontology.layout import MAPPINGS_RELATIVE, ONTOLOGY_RELATIVE
from kn_ontology.port import EvidenceSource
from kn_ontology.vault.metadata import TURTLE_PATH, OntologyProfile, concept_paths
from kn_ontology.vault.notes import add_mapping_notes, ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.profiles import ontology_findings
from kn_ontology.vault.validate.types import Finding, RenderedVault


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


@dataclass(frozen=True, slots=True)
class PlantedVault:
    """The records and the title one planted source renders from."""

    source: EvidenceSource
    ontology: BookOntology
    candidates: BookTermCandidates
    reviewed: BookTaxonomyMappings
    entities: list[EntityNode]
    turtle: str
    title: str


@dataclass(frozen=True, slots=True)
class _Note:
    rel: str
    path: Path
    body: str
    text: str


def render(planted: PlantedVault, profile: OntologyProfile) -> dict[str, bytes]:
    """Every file the profile adds to the vault, by relative path."""
    conventions = Conventions()
    ontology, reviewed = planted.ontology, planted.reviewed
    notes = ontology_notes(ontology, planted.title, planted.candidates, conventions, conventions)
    add_mapping_notes(
        notes, ontology.concepts, reviewed, MAPPINGS_RELATIVE, conventions, conventions
    )
    taxonomy = VaultTaxonomy(reviewed, concept_paths(ontology.concepts, conventions), conventions)
    assets = apply_profile(profile, notes, ontology, taxonomy, planted.title, planted.entities)
    return {path: text.encode("utf-8") for path, text in notes.items()} | assets


def findings(
    planted: PlantedVault, profile: OntologyProfile, files: dict[str, bytes]
) -> dict[str, list[list[str]]]:
    """Sorted ``[check, file, detail]`` rows with every source anchor, with none, and when the
    vault is checked under another book name."""
    source = planted.source
    texts = {doc.doc_id: doc.text for doc in source.docs}
    texts.update({path: payload.decode("utf-8") for path, payload in files.items()})
    records = {
        ONTOLOGY_RELATIVE: planted.ontology.model_dump_json().encode("ascii"),
        MAPPINGS_RELATIVE: planted.reviewed.model_dump_json().encode("ascii"),
    }
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        records[TURTLE_PATH] = planted.turtle.encode("ascii")
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        records.update({path: text.encode("utf-8") for path, text in texts.items()})
        for relative, payload in records.items():
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_bytes(payload)
        docs = [
            _Note(rel, root / rel, text.split("\n---\n", 1)[-1], text)
            for rel, text in sorted(texts.items())
            if rel.endswith(".md")
        ]
        vault = RenderedVault(
            root, profile.value, "manifest.json", source.source_sha256, planted.title, docs
        )
        anchors: dict[Path, set[str]] = {}
        for doc in source.docs:
            for fragment in doc.fragments:
                if fragment.note is not None:
                    path = (root / fragment.note.file).resolve()
                    anchors.setdefault(path, set()).add(fragment.note.anchor)
        renamed = replace(vault, book=f"Not {planted.title}")
        return {
            "intact": _rows(ontology_findings(vault, anchors, Conventions())),
            "unanchored": _rows(ontology_findings(vault, {}, Conventions())),
            "renamed": _rows(ontology_findings(renamed, anchors, Conventions())),
        }


def _rows(found: list[Finding]) -> list[list[str]]:
    return sorted([row.check, row.file, row.detail] for row in found)
