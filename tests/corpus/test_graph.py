from dataclasses import replace
from pathlib import Path

import pytest

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.corpus_graph import BookConcept, CorpusBook, CorpusDecision
from kn_ontology.corpus.graph import (
    BookPublication,
    book_publication,
    corpus_graph_bytes,
    group_corpus,
    hub_citations,
)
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


def test_equal_citations_keep_sources_separate_and_list_each_on_a_hub(tmp_path: Path) -> None:
    scheme = load_scheme(read_scheme_input(planted_reference_scheme(tmp_path)), tmp_path)
    citation = "Anon. (2020). Probes. Example Press."
    plain: list[BookPublication] = []
    cited: list[BookPublication] = []
    for slug, (source, claims) in (
        ("thermal", planted_second_source()),
        ("pulse", planted_source()),
    ):
        ontology = assemble_ontology(source, claims)
        book = CorpusBook(slug=slug, source_sha256=source.source_sha256)
        terms = collect_candidates(source, CandidateConfig(), claims)
        proposed = align(source, ontology, terms, [scheme], {})
        sensor = next(row for row in proposed.mappings if row.reference_label == "Sensor")
        reviewed = align(source, ontology, terms, [scheme], {sensor.mapping_id: "accepted"})
        conventions = MarkdownConventions()
        plain.append(book_publication(book, ontology, reviewed, conventions, slug))
        cited.append(
            book_publication(book, ontology, reviewed, conventions, slug, citation=citation)
        )

    record = group_corpus(cited)
    assert corpus_graph_bytes(record) == corpus_graph_bytes(group_corpus(plain))
    assert citation.encode("ascii") not in corpus_graph_bytes(record)
    (hub,) = record.hubs
    assert len(record.books) == 2 and len({row.source_sha256 for row in hub.members}) == 2
    assert hub_citations(hub, cited) == [citation, citation]
    assert hub_citations(hub, plain) == []
    first = hub.members[0].source_sha256
    partly = [
        replace(row, citation=None) if row.book.source_sha256 == first else row for row in cited
    ]
    assert hub_citations(hub, partly) == [citation]
    named = [replace(row, citation=row.book.slug) for row in cited]
    order = {row.book.source_sha256: row.book.slug for row in cited}
    assert hub_citations(hub, named) == [order[row.source_sha256] for row in hub.members]
    with pytest.raises(ValueError, match="one non-empty line"):
        book_publication(cited[-1].book, ontology, reviewed, conventions, "x", citation="a\nb")
