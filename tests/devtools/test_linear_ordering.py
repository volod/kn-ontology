import json
from dataclasses import replace
from itertools import permutations

from kn_ontology.devtools.linear_ordering.evaluation import report
from kn_ontology.devtools.linear_ordering.fixtures import fixtures
from kn_ontology.devtools.linear_ordering.order import Comparison, Reading, compare
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document


def _case(name: str) -> Comparison:
    source, claims = dict(fixtures())[name]
    return compare(source, assemble_ontology(source, claims))


def _links(comparison: Comparison, reading: Reading) -> dict[str, tuple[str, int, str]]:
    return {
        comparison.concept_keys[cid]: (link.doc_id, link.char_start, link.text)
        for cid, link in reading.links.items()
    }


def test_reorders_units_and_recomputes_first_links() -> None:
    result = _case("reorderable")
    baseline = result.source_order
    proposed = result.relation_aware
    assert baseline.units == ("timing.md", "probe.md", "background.md", "sensor.md")
    assert proposed.units == ("background.md", "sensor.md", "probe.md", "timing.md")
    assert set(baseline.constraints.values()) == {"reversed"}
    assert set(proposed.constraints.values()) == {"satisfied"}
    assert {row.kind for row in result.relationships} == {"broader", "part-of"}
    assert _links(result, baseline) == {
        "timing module": ("timing.md", 0, "Timing module"),
        "pulse probe": ("timing.md", 25, "Pulse probe"),
        "sensor": ("probe.md", 110, "Sensor"),
    }
    assert _links(result, proposed) == {
        "sensor": ("sensor.md", 0, "Sensor"),
        "pulse probe": ("probe.md", 0, "Pulse  detector"),
        "timing module": ("timing.md", 0, "Timing module"),
    }
    assert not result.blocked_units
    assert not result.excluded_mentions


def test_preserves_progress_and_reports_cycle_and_fixed_unit_conflict() -> None:
    result = _case("conflicts")
    ids = {result.concept_keys[row.subject]: row.relationship_id for row in result.relationships}
    assert result.relation_aware.units == (
        "instrument.md",
        "gauge.md",
        "alpha.md",
        "beta.md",
        "rotor.md",
    )
    assert set(result.cycle_relationship_ids) == {ids["alpha"], ids["beta"]}
    assert result.blocked_units == {
        "alpha.md": (ids["alpha"],),
        "beta.md": (ids["beta"],),
        "rotor.md": (ids["rotor"],),
    }
    assert result.source_order.constraints == {
        ids["alpha"]: "reversed",
        ids["beta"]: "satisfied",
        ids["rotor"]: "reversed",
        ids["gauge"]: "reversed",
    }
    assert result.relation_aware.constraints == {
        **result.source_order.constraints,
        ids["gauge"]: "satisfied",
    }


def test_withholds_ambiguous_and_unresolved_mentions() -> None:
    result = _case("ambiguous")
    assert result.source_order == result.relation_aware
    assert set(result.relation_aware.constraints.values()) == {"missing-first-mention"}
    assert not result.blocked_units
    assert _links(result, result.relation_aware) == {
        "seal#1": ("observations.md", 43, "Pinniped"),
        "sensor": ("observations.md", 61, "Sensor"),
        "pulse probe": ("observations.md", 109, "Pulse probe"),
    }
    excluded = result.excluded_mentions
    assert [(mention.text, mention.status) for mention in excluded] == [
        ("Sensor", "unresolved-source"),
        ("Seal", "ambiguous"),
        ("Current pulse probe", "ambiguous"),
    ]
    assert not excluded[0].evidence
    assert {result.concept_keys[cid] for cid in excluded[1].candidates} == {"seal#1", "seal#2"}
    assert {result.concept_keys[cid] for cid in excluded[2].candidates} == {
        "current pulse",
        "pulse probe",
    }


def test_proposed_orders_reach_the_best_scores_on_the_planted_units() -> None:
    for _, (source, claims) in fixtures():
        ontology = assemble_ontology(source, claims)
        glossary = tuple(doc for doc in source.docs if doc.role != "body")
        units = tuple(doc for doc in source.docs if doc.role == "body")
        result = compare(source, ontology)
        scores = (
            tuple(
                compare(
                    replace(source, docs=glossary + order), ontology
                ).source_order.constraints.values()
            ).count("satisfied")
            for order in permutations(units)
        )
        assert tuple(result.relation_aware.constraints.values()).count("satisfied") == max(scores)


def test_withholds_an_accepted_label_with_a_contested_alias_claim() -> None:
    source, claims = dict(fixtures())["reorderable"]
    sensor = markdown_document("sensor.md", "Sensor, also called Detector, starts the lesson.\n")
    source = MemoryEvidenceSource.from_documents(*source.docs[:-1], sensor)
    result = compare(source, assemble_ontology(source, claims))
    assert "detector" not in _links(result, result.relation_aware)
    (mention,) = result.excluded_mentions
    assert (mention.text, mention.status) == ("Detector", "ambiguous")
    assert {result.concept_keys[cid] for cid in mention.candidates} == {"detector", "sensor"}


def test_report_is_reproducible_and_links_preserve_original_evidence() -> None:
    first = report()
    assert first == report()
    assert first.isascii()
    assert json.loads(first).keys() == dict(fixtures()).keys()
    for _, (source, claims) in fixtures():
        docs = {doc.doc_id: doc for doc in source.docs}
        ontology = assemble_ontology(source, claims)
        before = ontology.model_dump_json()
        result = compare(source, ontology)
        reordered = ontology.model_copy(
            update={
                "concepts": ontology.concepts[::-1],
                "relationships": ontology.relationships[::-1],
            }
        )
        assert result == compare(source, reordered)
        assert ontology.model_dump_json() == before
        for reading in (result.source_order, result.relation_aware):
            for link in reading.links.values():
                doc = docs[link.doc_id]
                assert doc.text[link.char_start : link.char_end] == link.text
                assert [(row.doc_id, row.char_start, row.char_end) for row in link.evidence] == [
                    (link.doc_id, link.char_start, link.char_end)
                ]
                assert link.evidence[0].note == doc.fragments[0].note
