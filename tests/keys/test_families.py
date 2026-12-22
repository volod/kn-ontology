"""Every record family of the planted sources carries registered keys and repeats byte for byte.

A planted collision forces one kind's keys to coincide. Each dictionary, deduplication and
publication boundary must then fail as a key conflict instead of merging or overwriting.
"""

import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from kn_ontology import keys
from kn_ontology.contracts.anchors import EvidenceReference, TextSelector
from kn_ontology.contracts.statements import sorted_evidence
from kn_ontology.corpus.graph import book_publication, group_corpus
from kn_ontology.devtools import (
    anchor_resolution,
    coverage_profiles,
    knowledge_maps,
    passage_index,
    profile_statements,
    snapshot_replay,
)
from kn_ontology.devtools.compatibility.outputs import outputs
from kn_ontology.devtools.compatibility.vault import Conventions
from kn_ontology.graph.native import term_graph
from kn_ontology.keys import KEYS, Ledger, _codec, identify
from kn_ontology.maps.project import project_knowledge_maps
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.book import Book
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.profiles.review import ReviewOrderError, decision_order
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.taxonomy.align import align
from kn_ontology.testing import planted_second_source, planted_source
from kn_ontology.testing.knowledge_maps import planted_maps
from kn_ontology.testing.passages import planted_passages
from kn_ontology.testing.snapshots import PLANTED_COLLECTION
from kn_ontology.testing.statements import chained, decide
from tests.keys.fixtures import example

KEY = re.compile(r"\b[a-z][a-z0-9]{0,11}-[0-9a-f]{32}\b")
# Identifier shapes of releases 1.0.0 and 2.0.0; none may survive in a 3.0.0 record.
LEGACY = re.compile(
    r"\b(?:[crq]-[0-9a-f]{16}|(?:m|rev|snap|ref|st|idn|dec|cf|pass|prev|node|edge|cov|lex|"
    r"reference)-[0-9a-f]{64}|(?:entity|reference):[0-9a-f]{64})\b"
)
RUNS: dict[str, Callable[[Path], object]] = {
    "anchors": anchor_resolution.run,
    "coverage": coverage_profiles.run,
    "maps": knowledge_maps.run,
    "passages": passage_index.run,
    "statements": profile_statements.report,
    "snapshots": snapshot_replay.run,
}
CONFLICT = r"identity\.conflict|unique|distinct|duplicate|share the key|names two"


def _texts(root: Path) -> Iterator[tuple[Path, str]]:
    for path in sorted(root.rglob("*")):
        if path.suffix in {".json", ".md", ".ttl"}:
            yield path, path.read_text(encoding="utf-8")


@pytest.mark.parametrize("run", sorted(RUNS))
def test_every_planted_record_family_carries_registered_keys(tmp_path: Path, run: str) -> None:
    RUNS[run](tmp_path / "first")
    RUNS[run](tmp_path / "again")
    found = set()
    for path, text in _texts(tmp_path / "first"):
        assert not LEGACY.search(text), f"{path.name} holds a legacy identifier"
        found.update(KEY.findall(text))
        again = tmp_path / "again" / path.relative_to(tmp_path / "first")
        assert again.read_text(encoding="utf-8") == text, f"{path.name} does not repeat"
    labels = {KEYS.kind(key).label for key in found}
    assert labels and labels <= {kind.label for kind in KEYS.registry.kinds}


def test_default_families_repeat_and_use_only_registered_keys() -> None:
    first, again = outputs(), outputs()
    assert first == again
    text = json.dumps(first)
    assert not LEGACY.search(text)
    assert {KEYS.kind(key).label for key in KEY.findall(text)} == {"c"}


@pytest.fixture
def collide(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Make every key of one kind equal, whatever its identifying content."""

    def force(label: str) -> None:
        code = next(kind.code for kind in KEYS.registry.kinds if kind.label == label)
        original = _codec._pack

        def packed(kind: int, digest: str, day: int | None) -> tuple[str, bytes]:
            return original(kind, "0" * 64 if kind == code else digest, day)

        monkeypatch.setattr(keys, "_pack", packed)

    return force


def test_planted_collisions_never_merge_book_records(collide: Callable[[str], None]) -> None:
    source, claims = planted_source()
    spans = list(assemble_ontology(source, claims).concepts[0].evidence)
    for label in ("c", "r"):
        collide(label)
        with pytest.raises(ValueError, match=CONFLICT):
            assemble_ontology(source, claims)
    collide("q")
    book = Book(source.source_sha256)
    book.propose("concept", "unresolved-text", "glossary", "One", spans)
    with pytest.raises(ValueError, match=CONFLICT):
        book.propose("concept", "unresolved-text", "glossary", "Two", spans)


def test_planted_collisions_never_merge_mappings_nodes_or_hubs(
    collide: Callable[[str], None], scheme: object
) -> None:
    books = [_reviewed(fixture, scheme) for fixture in (planted_source, planted_second_source)]
    for label, build in (
        ("m", lambda: [_reviewed(planted_source, scheme)]),
        ("refc", lambda: [term_graph(*row) for row in books]),
        ("hub", lambda: group_corpus([_publication(row) for row in books])),
    ):
        collide(label)
        with pytest.raises(ValueError, match=CONFLICT):
            build()


def test_planted_collisions_never_merge_references_passages_maps_or_decisions(
    collide: Callable[[str], None], tmp_path: Path
) -> None:
    first, second = (_reference(start) for start in (0, 5))
    maps = planted_maps(tmp_path / "maps")
    record = maps.record()
    collide("ref")
    with pytest.raises(ValueError, match=CONFLICT):
        sorted_evidence([first, second])
    collide("pass")
    fixture = planted_passages()
    store = LocalSnapshotPublisher(tmp_path / "passages")
    snapshot = store.publish(PLANTED_COLLECTION, fixture.documents)
    with pytest.raises(ValueError, match=CONFLICT):
        build_passage_catalog(snapshot, store, fixture.scope(snapshot), completeness="complete")
    for label in ("node", "edge"):
        collide(label)
        with pytest.raises(ValueError, match=CONFLICT):
            project_knowledge_maps(maps.snapshot, maps.catalog, maps.profile, record)
    statement = record.statements[0].statement.statement_id
    collide("dec")
    log = chained([decide(statement, "accepted", "2026-04-01", "a")])
    other = chained([decide(statement, "rejected", "2026-04-01", "b")])
    with pytest.raises(ReviewOrderError, match=CONFLICT):
        decision_order([*log, *other])


def test_a_ledger_admits_exact_repeats_and_refuses_collisions(
    collide: Callable[[str], None],
) -> None:
    ledger = Ledger()
    fields = {"source_id": "example:a", "content": "1" * 64}
    collide("rev")
    assert ledger.admit(identify("rev", fields)) is True
    assert ledger.admit(identify("rev", fields)) is False
    with pytest.raises(ValueError, match=CONFLICT):
        ledger.admit(identify("rev", {**fields, "source_id": "example:b"}))


@pytest.fixture(scope="module")
def scheme(tmp_path_factory: pytest.TempPathFactory) -> object:
    from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
    from kn_ontology.testing import planted_reference_scheme

    root = tmp_path_factory.mktemp("scheme")
    return load_scheme(read_scheme_input(planted_reference_scheme(root)), root)


def _reviewed(fixture: Callable[[], tuple], scheme: object) -> tuple:
    from kn_ontology.candidates.config import CandidateConfig
    from kn_ontology.candidates.extract import collect_candidates

    source, claims = fixture()
    ontology = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    proposed = align(source, ontology, candidates, [scheme], {})
    verdicts = {row.mapping_id: "accepted" for row in proposed.mappings}
    return source, ontology, candidates, align(source, ontology, candidates, [scheme], verdicts)


def _publication(row: tuple) -> object:
    from kn_ontology.contracts.corpus_graph import CorpusBook

    source, ontology, _, reviewed = row
    book = CorpusBook(slug=source.docs[0].doc_id.split("-")[0], source_sha256=source.source_sha256)
    return book_publication(book, ontology, reviewed, Conventions(), book.slug)


def _reference(start: int) -> EvidenceReference:
    selector = TextSelector(kind="text", char_start=start, char_end=start + 3)
    return EvidenceReference(
        source_id="example:pulse",
        revision_id=example("rev"),
        artifact="pulse.md",
        artifact_sha256="1" * 64,
        selector=selector,
    )
