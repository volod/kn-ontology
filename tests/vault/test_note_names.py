"""No two vault paths differ only by case, whatever slug a producer supplies."""

import pytest

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import Concept, GlossarySource, concept_identity
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.terms import sense_digest
from kn_ontology.testing import planted_source
from kn_ontology.vault.metadata import OntologyProfile, case_collisions, concept_paths
from kn_ontology.vault.notes import note_names, ontology_notes
from kn_ontology.vault.profiles import apply_profile
from kn_ontology.vault.taxonomy import VaultTaxonomy
from tests.vault.conventions import MarkdownConventions

SOURCE = "b" * 64


class CaseKeepingVault:
    """A producer slug that keeps letter case, as some vault conventions do."""

    home_note = "index.md"

    def slug(self, text: str) -> str:
        return "-".join(text.split())

    def shown(self, text: str) -> str:
        return text


def _concept(label: str) -> Concept:
    sense = sense_digest(None)
    span = EvidenceSpan.model_validate(
        {
            "doc_id": "glossary.md",
            "char_start": 0,
            "char_end": 1,
            "role": "term",
            "method": "glossary",
            "locators": [],
        }
    )
    return Concept(
        concept_id=concept_identity(SOURCE, label, sense).text,
        key=label.casefold(),
        label=label,
        sense_sha256=sense,
        sources=[GlossarySource(kind="glossary")],
        evidence=[span],
    )


def test_note_names_never_differ_only_by_case() -> None:
    concepts = [_concept("Pulse-Probe"), _concept("Pulse probe")]
    names = note_names(concepts, CaseKeepingVault())
    assert sorted(names.values()) == ["Pulse-Probe", "Pulse-probe-2"]
    assert case_collisions(f"concepts/{name}.md" for name in names.values()) == []


def test_case_collisions_name_every_member_of_a_clash() -> None:
    paths = ["concepts/Sensor.md", "concepts/sensor.md", "concepts/probe.md"]
    assert case_collisions(paths) == ["concepts/Sensor.md", "concepts/sensor.md"]


def test_a_profile_refuses_paths_that_differ_only_by_case() -> None:
    source, claims = planted_source()
    record = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    vault = MarkdownConventions()
    taxonomy = VaultTaxonomy(None, concept_paths(record.concepts, vault), vault)
    notes = ontology_notes(record, "Pulse", candidates, vault, vault)
    apply_profile(OntologyProfile.CORE, dict(notes), record, taxonomy, "Pulse", [])
    clashing = {**notes, "Concepts/Sensor.md": "A note a case-insensitive disk would merge.\n"}
    with pytest.raises(ValueError, match=r"differ only by case: Concepts/Sensor\.md"):
        apply_profile(OntologyProfile.CORE, clashing, record, taxonomy, "Pulse", [])
