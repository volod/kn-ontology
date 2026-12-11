"""The planted vault rendered in one profile, written to disk the way a producer would."""

from dataclasses import dataclass
from pathlib import Path

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.evidence import NoteLocator
from kn_ontology.graph.native import term_graph
from kn_ontology.graph.skos import skos_turtle
from kn_ontology.graph.terms import entity_nodes
from kn_ontology.layout import MAPPINGS_RELATIVE, ONTOLOGY_RELATIVE
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.taxonomy.align import align
from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
from kn_ontology.testing import (
    MemoryEvidenceSource,
    markdown_document,
    planted_source,
    scheme_manifest,
)
from kn_ontology.vault.metadata import TURTLE_PATH, OntologyProfile, concept_paths
from kn_ontology.vault.notes import add_mapping_notes, ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.types import RenderedVault
from tests.vault.conventions import MarkdownConventions

SOURCE_DOCS = frozenset({"pulse-glossary.md", "pulse-body.md", "cycle.md", "acronyms.md"})


@dataclass(frozen=True)
class Note:
    rel: str
    path: Path
    body: str
    text: str


@dataclass(frozen=True)
class ProfileFixture:
    vault: RenderedVault
    anchors: dict[Path, set[str]]
    conventions: MarkdownConventions
    sensor_path: str
    reference_link: str
    files: dict[str, bytes]


def write_files(root: Path, files: dict[str, bytes]) -> None:
    for relative, payload in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


def render_vault(
    root: Path, profile: OntologyProfile, citation: str | None = None
) -> ProfileFixture:
    """Render the planted source in ``profile`` under ``root``, naming ``citation`` if given.

    ``files`` holds every file the profile adds and the Turtle, without the source notes.
    """
    original, claims = planted_source()
    source = MemoryEvidenceSource.from_documents(
        *original.docs,
        markdown_document("cycle.md", "Sensor is a type of Pulse probe."),
        markdown_document(
            "acronyms.md",
            "DPI: Detector Pulse Integrator",
            "acronyms",
            note=NoteLocator(kind="note", file="acronyms.md", anchor="terms"),
        ),
    )
    record = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    root.mkdir(parents=True, exist_ok=True)
    csv = root / "terms.csv"
    csv.write_text(
        "id,pref_label,alt_labels,broader\nsensor,Sensor,,\nprobe,Pulse probe,,\n", encoding="ascii"
    )
    scheme = load_scheme(read_scheme_input(scheme_manifest(csv, "fixture")), root)
    proposals = align(source, record, candidates, [scheme], {})
    sensor = next(row for row in proposals.mappings if row.reference_label == "Sensor")
    alignment = align(source, record, candidates, [scheme], {sensor.mapping_id: "accepted"})
    conventions = MarkdownConventions()
    taxonomy = VaultTaxonomy(alignment, concept_paths(record.concepts, conventions), conventions)
    notes = {doc.doc_id: doc.text for doc in source.docs}
    notes.update(ontology_notes(record, "Pulse", candidates, conventions, conventions))
    add_mapping_notes(
        notes, record.concepts, alignment, MAPPINGS_RELATIVE, conventions, conventions
    )
    entities = list(entity_nodes(source, candidates))
    assets = apply_profile(profile, notes, record, taxonomy, "Pulse", entities, citation=citation)
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        graph = term_graph(source, record, candidates, alignment)
        assets[TURTLE_PATH] = skos_turtle(graph, citation=citation).encode("ascii")
    assert all(notes[doc.doc_id] == doc.text for doc in source.docs)
    files = {path: text.encode("utf-8") for path, text in notes.items()} | assets
    files = {path: payload for path, payload in files.items() if path not in SOURCE_DOCS}
    records = {
        ONTOLOGY_RELATIVE: record.model_dump_json().encode("ascii"),
        MAPPINGS_RELATIVE: alignment.model_dump_json().encode("ascii"),
    }
    write_files(root, assets | records)
    rendered = [
        Note(rel, root / rel, text.split("\n---\n", 1)[-1], text) for rel, text in notes.items()
    ]
    anchors = {
        root / "pulse-glossary.md": {"terms"},
        root / "pulse-body.md": {"passage"},
        root / "acronyms.md": {"terms"},
    }
    vault = RenderedVault(
        root, profile.value, "manifest.json", source.source_sha256, "Pulse", rendered, citation
    )
    link = taxonomy.link(sensor)
    return ProfileFixture(
        vault, anchors, conventions, taxonomy.concepts[sensor.concept_id], link, files
    )
