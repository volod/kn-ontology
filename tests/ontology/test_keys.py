"""Concept keys follow each sense's own definition, never its display ordinal."""

from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.testing.markdown import MemoryEvidenceSource
from kn_ontology.testing.planted import _example

# One logical source revision, so only the glossary edit can move a key.
SOURCE = "a" * 64


def _assemble(*terms: tuple[str, str]) -> BookOntology:
    source, claims = _example("alpha", terms, "Alpha is a type of Beta.\n")
    return assemble_ontology(MemoryEvidenceSource(SOURCE, source.docs), claims)


def test_an_inserted_definition_keeps_every_existing_sense_key() -> None:
    before = _assemble(("Alpha", "First meaning."), ("Alpha", "Second meaning."))
    after = _assemble(
        ("Alpha", "Inserted meaning."), ("Alpha", "First meaning."), ("Alpha", "Second meaning.")
    )
    old = {row.definition: row for row in before.concepts}
    new = {row.definition: row for row in after.concepts}
    assert all(new[text].concept_id == row.concept_id for text, row in old.items())
    assert new["Inserted meaning."].concept_id not in {row.concept_id for row in old.values()}
    # The display ordinal moves to the inserted sense; the key stays with its definition.
    assert (old["First meaning."].key, new["First meaning."].key) == ("alpha#1", "alpha#2")
    assert new["Inserted meaning."].key == "alpha#1"


def test_a_label_with_a_number_sign_never_meets_a_numbered_sense() -> None:
    record = _assemble(
        ("Alpha", "First meaning."), ("Alpha", "Second meaning."), ("Alpha#1", "A label.")
    )
    by_label = {(row.label, row.key): row.concept_id for row in record.concepts}
    assert set(by_label) == {("Alpha", "alpha#1"), ("Alpha", "alpha#2"), ("Alpha#1", "alpha#1")}
    assert len(set(by_label.values())) == 3


def test_one_definition_keeps_its_key_when_a_second_one_is_printed() -> None:
    single = _assemble(("Alpha", "First meaning."))
    double = _assemble(("Alpha", "First meaning."), ("Alpha", "Second meaning."))
    (only,) = single.concepts
    assert only.key == "alpha" and only.sense is None
    assert only.concept_id in {row.concept_id for row in double.concepts}
