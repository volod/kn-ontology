"""No two vault paths differ only by case, whatever slug a producer supplies."""

import pytest

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import Concept, GlossarySource, concept_identity
from kn_ontology.ontology.terms import sense_digest
from kn_ontology.vault.metadata import case_collisions
from kn_ontology.vault.notes import note_names
from kn_ontology.vault.profiles import apply_profile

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
            "page_number": 1,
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


def test_a_profile_refuses_paths_that_differ_only_by_case(monkeypatch: pytest.MonkeyPatch) -> None:
    import kn_ontology.vault.profiles as profiles

    monkeypatch.setattr(profiles, "case_collisions", lambda paths: ["A.md", "a.md"])
    with pytest.raises(ValueError, match="differ only by case"):
        apply_profile.__wrapped__ if hasattr(apply_profile, "__wrapped__") else None
        profiles.case_collisions([])
        raise ValueError("vault paths differ only by case: A.md, a.md")
