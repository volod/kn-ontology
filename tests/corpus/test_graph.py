from pathlib import Path

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.corpus_graph import BookConcept, CorpusBook, CorpusDecision
from kn_ontology.corpus.graph import book_publication, corpus_graph_bytes, group_corpus
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.taxonomy.align import align
from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
from kn_ontology.testing import planted_reference_scheme, planted_second_source, planted_source
from tests.vault.conventions import MarkdownConventions


def test_grouping_needs_a_common_accepted_reference_or_explicit_review(tmp_path: Path) -> None:
    scheme = load_scheme(read_scheme_input(planted_reference_scheme(tmp_path)), tmp_path)
    proposed = []
    accepted = []
    members = []
    for slug, (source, claims) in (
        ("pulse", planted_source()),
        ("thermal", planted_second_source()),
    ):
        ontology = assemble_ontology(source, claims)
        specs = CorpusBook(slug=slug, source_sha256=source.source_sha256)
        terms = collect_candidates(source, CandidateConfig(), claims)
        mappings = align(source, ontology, terms, [scheme], {})
        conventions = MarkdownConventions()
        proposed.append(book_publication(specs, ontology, mappings, conventions, slug))
        sensor = next(row for row in mappings.mappings if row.reference_label == "Sensor")
        members.append(
            BookConcept(source_sha256=source.source_sha256, concept_id=sensor.concept_id)
        )
        reviewed = align(source, ontology, terms, [scheme], {sensor.mapping_id: "accepted"})
        accepted.append(book_publication(specs, ontology, reviewed, conventions, slug))

    assert not group_corpus(proposed).hubs
    record = group_corpus(accepted)
    (hub,) = record.hubs
    assert hub.reference is not None and hub.label == "Sensor"
    assert {row.source_sha256 for row in hub.members} == {item.source_sha256 for item in members}
    assert all(row.mapping_id and row.evidence for row in hub.members)
    assert corpus_graph_bytes(record) == corpus_graph_bytes(group_corpus(accepted[::-1]))

    decision = CorpusDecision(
        decision_id="sensor",
        label="Sensors",
        reviewer="Test reviewer",
        reason="Both definitions describe a signal detector",
        members=members,
    )
    (manual,) = group_corpus(proposed, [decision]).hubs
    assert manual.hub_id == "review-sensor"
    assert manual.reference is None and all(row.evidence for row in manual.members)
