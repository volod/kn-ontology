"""A saved mapping verdict binds to the exact supporting text, never to a changed reading."""

from pathlib import Path

import pytest

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings, MappingDecision
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.taxonomy.align import align
from kn_ontology.taxonomy.decisions import read_decisions, save_decision
from kn_ontology.taxonomy.input import Scheme, load_scheme, read_scheme_input
from kn_ontology.testing import planted_reference_scheme
from kn_ontology.testing.markdown import MemoryEvidenceSource
from kn_ontology.testing.planted import _example
from kn_ontology.testing.review import FolderReviewStore

# One logical source revision, so only the printed definition differs between readings.
SOURCE = "c" * 64
PROBE = ("Pulse probe", "A sensor that detects pulses.")


@pytest.fixture(scope="module")
def scheme(tmp_path_factory: pytest.TempPathFactory) -> Scheme:
    root = tmp_path_factory.mktemp("scheme")
    return load_scheme(read_scheme_input(planted_reference_scheme(root)), root)


def _align(
    definition: str, scheme: Scheme, decisions: dict[str, MappingDecision]
) -> BookTaxonomyMappings:
    planted, claims = _example(
        "pulse", (("Sensor", definition), PROBE), "Pulse probe is a type of Sensor.\n"
    )
    source = MemoryEvidenceSource(SOURCE, planted.docs)
    ontology = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    return align(source, ontology, candidates, [scheme], decisions)


def test_a_saved_verdict_applies_only_to_its_exact_supporting_text(
    scheme: Scheme, tmp_path: Path
) -> None:
    proposed = _align("A device that responds to a signal.", scheme, {})
    sensor = next(row for row in proposed.mappings if row.reference_label == "Sensor")
    store = FolderReviewStore(tmp_path)
    with store.lock():
        save_decision(store, sensor.mapping_id, "accepted")
    saved = read_decisions(store)
    unchanged = _align("A device that responds to a signal.", scheme, saved)
    assert {row.mapping_id: row.state for row in unchanged.mappings}[
        sensor.mapping_id
    ] == "accepted"
    changed = _align("A device that responds to signals.", scheme, saved)
    assert sensor.mapping_id not in {row.mapping_id for row in changed.mappings}
    assert all(row.state == "proposed" for row in changed.mappings)
