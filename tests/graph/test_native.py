from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

import pytest
from rdflib import SKOS, Graph

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.graph import BookKnowledgeGraph
from kn_ontology.graph.native import term_graph
from kn_ontology.graph.skos import skos_turtle
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.taxonomy.align import align
from kn_ontology.taxonomy.decisions import read_decisions, save_decision
from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
from kn_ontology.testing import planted_reference_scheme, planted_source


@dataclass
class ReviewRecords:
    records: dict[str, bytes] = field(default_factory=dict)
    lock: RLock = field(default_factory=RLock)

    def read(self, name: str) -> bytes | None:
        return self.records.get(name)

    def write(self, name: str, text: str) -> None:
        self.records[name] = text.encode("ascii")


def test_reviewed_mappings_enter_the_typed_graph_and_skos(tmp_path: Path) -> None:
    source, claims = planted_source()
    book = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    spec = read_scheme_input(planted_reference_scheme(tmp_path))
    scheme = load_scheme(spec, tmp_path)
    assert scheme.metadata.verification == "verified"

    store = ReviewRecords()
    proposals = align(source, book, candidates, [scheme], read_decisions(store))
    graph = term_graph(source, book, candidates, proposals)
    assert {edge.kind for edge in graph.edges} == {"asserted"}
    sensor = next(row for row in proposals.mappings if row.reference_label == "Sensor")
    assert sensor.state == "proposed" and sensor.evidence and sensor.score > 0

    with store.lock:
        save_decision(store, sensor.mapping_id, "accepted")
        with pytest.raises(ValueError, match="already has a decision"):
            save_decision(store, sensor.mapping_id, "rejected")
    reviewed = align(source, book, candidates, [scheme], read_decisions(store))
    graph = term_graph(source, book, candidates, reviewed)
    mapped = [edge for edge in graph.edges if edge.kind == "mapped"]
    assert [(edge.mapping_id, edge.evidence) for edge in mapped] == [
        (sensor.mapping_id, sensor.evidence)
    ]
    assert BookKnowledgeGraph.model_validate_json(graph.model_dump_json()) == graph
    turtle = skos_turtle(graph)
    assert turtle == skos_turtle(graph)
    assert (
        len(
            list(Graph().parse(data=turtle, format="turtle").triples((None, SKOS.exactMatch, None)))
        )
        == 1
    )


def test_scheme_checksum_and_verification_are_enforced(tmp_path: Path) -> None:
    spec = read_scheme_input(planted_reference_scheme(tmp_path))
    conflicting = spec.model_copy(update={"verification": "unverified"})
    with pytest.raises(ValueError, match="verification"):
        load_scheme(conflicting, tmp_path)
    spec.path(tmp_path).write_text("changed", encoding="ascii")
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_scheme(spec, tmp_path)
