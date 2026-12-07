from dataclasses import dataclass, replace
from pathlib import Path

import pytest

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
from kn_ontology.vault.metadata import (
    ENTITY_DIR,
    MAPPING_REVIEW,
    TAG_DICTIONARY,
    TURTLE_PATH,
    OntologyProfile,
    concept_paths,
)
from kn_ontology.vault.notes import add_mapping_notes, ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.tags import CYCLE_REVIEW
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.metadata import parse_properties
from kn_ontology.vault.validate.profiles import ontology_findings
from kn_ontology.vault.validate.types import RenderedVault
from tests.vault.conventions import MarkdownConventions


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


def _write_assets(root: Path, assets: dict[str, bytes]) -> None:
    for relative, payload in assets.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


@pytest.fixture(params=list(OntologyProfile))
def rendered_vault(tmp_path: Path, request: pytest.FixtureRequest) -> ProfileFixture:
    profile = request.param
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
    csv = tmp_path / "terms.csv"
    csv.write_text(
        "id,pref_label,alt_labels,broader\nsensor,Sensor,,\nprobe,Pulse probe,,\n", encoding="ascii"
    )
    scheme = load_scheme(read_scheme_input(scheme_manifest(csv, "fixture")), tmp_path)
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
    assets = apply_profile(
        profile, notes, record, taxonomy, "Pulse", list(entity_nodes(source, candidates))
    )
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        assets[TURTLE_PATH] = skos_turtle(term_graph(source, record, candidates, alignment)).encode(
            "ascii"
        )
    assets[ONTOLOGY_RELATIVE] = record.model_dump_json().encode("ascii")
    assets[MAPPINGS_RELATIVE] = alignment.model_dump_json().encode("ascii")
    _write_assets(tmp_path, assets)
    assert all(notes[doc.doc_id] == doc.text for doc in source.docs)
    rendered = [
        Note(rel, tmp_path / rel, text.split("\n---\n", 1)[-1], text) for rel, text in notes.items()
    ]
    anchors = {
        tmp_path / "pulse-glossary.md": {"terms"},
        tmp_path / "pulse-body.md": {"passage"},
        tmp_path / "acronyms.md": {"terms"},
    }
    vault = RenderedVault(
        tmp_path, profile.value, "manifest.json", source.source_sha256, "Pulse", rendered
    )
    return ProfileFixture(
        vault, anchors, conventions, taxonomy.concepts[sensor.concept_id], taxonomy.link(sensor)
    )


def test_planted_profile_projects_reviewed_links_and_reports_missing_anchors(
    rendered_vault: ProfileFixture,
) -> None:
    fixture = rendered_vault
    vault = fixture.vault
    docs = {doc.rel: doc for doc in vault.docs}
    assert not ontology_findings(vault, fixture.anchors, fixture.conventions)
    sensor = docs[fixture.sensor_path]
    assert "exactMatch Sensor" in sensor.body
    review = docs[MAPPING_REVIEW].text
    assert "proposed exactMatch" in review and "accepted exactMatch" in review
    assert fixture.reference_link in review
    if vault.profile == OntologyProfile.TAG_ONTOLOGY:
        assert "Cyclic broader links" in docs[CYCLE_REVIEW].body
        assert fixture.reference_link not in sensor.body
        assert len(parse_properties(sensor.text)["tags"]) == 2
    elif vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        assert f"exactMatch:: {fixture.reference_link}" in sensor.body
    else:
        assert parse_properties(sensor.text)["mapped_exact"] == [fixture.reference_link]

    findings = ontology_findings(vault, {}, fixture.conventions)
    assert any("block anchor" in row.detail and row.file == fixture.sensor_path for row in findings)


def test_profile_validation_detects_damaged_view_and_assets(rendered_vault: ProfileFixture) -> None:
    fixture = rendered_vault
    vault = fixture.vault
    notes = {doc.rel: doc for doc in vault.docs}
    notes[MAPPING_REVIEW] = replace(notes[MAPPING_REVIEW], text="---\nbook: Pulse\n---\n")
    sensor = notes[fixture.sensor_path]
    notes[fixture.sensor_path] = replace(
        sensor, text=sensor.text.replace('book: "Pulse"', 'book: "Other"')
    )
    if vault.profile in {OntologyProfile.OPEN_ONTOLOGIES, OntologyProfile.ONTOMARK}:
        entity = next(doc for doc in notes.values() if doc.rel.startswith(f"{ENTITY_DIR}/"))
        notes[entity.rel] = replace(entity, text=entity.text.replace("evidence:", "other:"))
    if vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        notes[fixture.sensor_path] = replace(notes[fixture.sensor_path], body="No inline fields")
        (vault.root / TURTLE_PATH).write_text("", encoding="ascii")
    elif vault.profile == OntologyProfile.TAG_ONTOLOGY:
        (vault.root / TAG_DICTIONARY).write_text(
            '{"unused":{"description":"Unused","broader":[]}}', encoding="ascii"
        )
    else:
        _write_assets(vault.root, {TAG_DICTIONARY: b"{}", TURTLE_PATH: b""})
    damaged = replace(vault, docs=list(notes.values()))
    findings = ontology_findings(damaged, fixture.anchors, fixture.conventions)
    details = {row.detail for row in findings}
    assert {"concept properties or evidence differ", "taxonomy note properties differ"} <= details
    if vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        assert {
            "invalid class, individual, or property metadata",
            "inline relation fields differ",
            "missing native SKOS scheme",
            "SKOS labels differ from source ontology",
        } <= details
    elif vault.profile == OntologyProfile.TAG_ONTOLOGY:
        assert "profile tags are missing from the dictionary" in details
    else:
        assert {"dictionary is for tag-ontology", "Turtle file is for open-ontologies"} <= details
