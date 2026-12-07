from dataclasses import dataclass
from pathlib import Path

import pytest

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.graph.native import term_graph
from kn_ontology.graph.skos import skos_turtle
from kn_ontology.layout import ONTOLOGY_RELATIVE
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.testing import planted_source
from kn_ontology.vault.metadata import TURTLE_PATH, OntologyProfile, concept_paths
from kn_ontology.vault.notes import ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.profiles import ontology_findings
from kn_ontology.vault.validate.types import RenderedVault
from tests.vault.conventions import MarkdownConventions


@dataclass(frozen=True)
class Note:
    rel: str
    path: Path
    body: str
    text: str


@pytest.mark.parametrize("profile", list(OntologyProfile))
def test_planted_profile_preserves_source_and_validates(
    tmp_path: Path, profile: OntologyProfile
) -> None:
    source, claims = planted_source()
    record = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    conventions = MarkdownConventions()
    taxonomy = VaultTaxonomy(None, concept_paths(record.concepts, conventions), conventions)
    notes = {doc.doc_id: doc.text for doc in source.docs}
    notes.update(ontology_notes(record, "Pulse", candidates, conventions, conventions))
    assets = apply_profile(profile, notes, record, taxonomy, "Pulse", [])
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        assets[TURTLE_PATH] = skos_turtle(term_graph(source, record, candidates, None)).encode(
            "ascii"
        )
    assets[ONTOLOGY_RELATIVE] = record.model_dump_json().encode("ascii")
    for relative, payload in assets.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    assert all(notes[doc.doc_id] == doc.text for doc in source.docs)
    rendered = [
        Note(rel, tmp_path / rel, text.split("\n---\n", 1)[-1], text) for rel, text in notes.items()
    ]
    anchors = {
        tmp_path / "pulse-glossary.md": {"terms"},
        tmp_path / "pulse-body.md": {"passage"},
    }
    vault = RenderedVault(
        tmp_path, profile.value, "manifest.json", source.source_sha256, "Pulse", rendered
    )
    assert not ontology_findings(vault, anchors, conventions)
    anchors.clear()
    assert any(
        "block anchor" in row.detail for row in ontology_findings(vault, anchors, conventions)
    )
