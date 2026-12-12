from pathlib import Path

import pytest

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.passages import PassageAlias, PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import ProvenanceEntry
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.passages.search import PassageIndex
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.passages import (
    NOTES,
    PULSE,
    PULSE_ALIASES,
    THERMAL,
    WITHHELD_ALIAS,
    WITHHELD_TOKEN,
    planted_passages,
    withheld_span,
)
from kn_ontology.testing.snapshots import PLANTED_COLLECTION


def test_lexical_explanations_filters_and_ties(tmp_path: Path) -> None:
    fixture = planted_passages()
    store = LocalSnapshotPublisher(tmp_path)
    snap = store.publish(PLANTED_COLLECTION, fixture.documents)
    index = PassageIndex(
        build_passage_catalog(snap, store, fixture.scope(snap), completeness="complete")
    )
    result = index.search("pulse probe")
    assert result.total == 3
    first = result.hits[0]
    assert first.text_terms == ("probe", "pulse") and first.text_phrase
    assert first.passage.key == "intro" and not first.matched_aliases
    matches = index.search("sensor").hits
    assert [hit.passage.reference.source_id for hit in matches] == [PULSE, THERMAL]
    assert matches[0].passage.passage_id != matches[1].passage.passage_id

    alias = index.search(PULSE_ALIASES[0], languages=("EN",)).hits[0]
    assert not alias.text_terms and not alias.text_phrase
    (match,) = alias.matched_aliases
    assert match.alias.language == "fr" and match.exact
    assert match.alias.normalization.version == "1"
    assert not index.search(PULSE_ALIASES[0], languages=("fr",)).hits
    assert index.search("cafe\u0301", source_ids=(NOTES,), languages=("fr",)).total == 1
    assert index.search("sensor", limit=0).total == 2
    assert not index.search("sensor", limit=0).hits
    assert index.search("sensor", source_ids=()).passage_count == 0
    assert index.search("!?").total == 0
    with pytest.raises(ValueError, match="nonnegative"):
        index.search("sensor", limit=-1)


def test_scope_and_alias_changes_invalidate_reuse(tmp_path: Path) -> None:
    fixture = planted_passages()
    store = LocalSnapshotPublisher(tmp_path)
    snap = store.publish(PLANTED_COLLECTION, fixture.documents)
    all_pulse = withheld_span(snap, fixture)
    broader = build_passage_catalog(snap, store, [all_pulse], completeness="complete")
    changed = PassageAlias(
        label="\u0928\u092e\u0938\u094d\u0924\u0947",
        language="hi",
        normalization=ProvenanceEntry(kind="other", name="manual", version="1"),
    )
    first = all_pulse.passages[0].model_copy(update={"aliases": (changed, changed)})
    narrowed = SourcePassages(source_id=PULSE, revision_id=all_pulse.revision_id, passages=(first,))
    catalog = build_passage_catalog(snap, store, [narrowed], completeness="partial", reuse=broader)
    clean = build_passage_catalog(snap, store, [narrowed], completeness="partial")
    assert catalog_bytes(catalog) == catalog_bytes(clean)
    assert all(
        token.encode("ascii") not in catalog_bytes(catalog)
        for token in (WITHHELD_TOKEN, WITHHELD_ALIAS)
    )
    index = PassageIndex(catalog)
    result = index.search(changed.label)
    assert (result.total, result.source_count, result.passage_count) == (1, 1, 1)
    assert result.completeness == "partial"
    assert [row.code for row in result.diagnostics] == ["scope-partial"]
    assert len(result.hits[0].matched_aliases) == 1
    assert index.search("\u0924").total == 0
    assert index.search(PULSE_ALIASES[0]).total == 0


def test_invisible_format_characters_do_not_split_words(tmp_path: Path) -> None:
    # PDF text layers keep soft hyphens and direction marks inside words. A zero-width space
    # marks a boundary between words.
    text = "Record the value in the mainte\u00adnance log. Check the pump\u200bhouse vent\u200e."
    store = LocalSnapshotPublisher(tmp_path)
    source = SourceInput("planted:log", (SourceArtifact("log.txt", text.encode()),))
    snap = store.publish(PLANTED_COLLECTION, [source])
    spec = PassageSpec(
        document_id="log",
        key="all",
        ordinal=0,
        language="en",
        artifact="log.txt",
        selector=TextSelector(kind="text", char_start=0, char_end=len(text)),
    )
    scope = SourcePassages(
        source_id="planted:log", revision_id=snap.sources[0].revision_id, passages=(spec,)
    )
    index = PassageIndex(build_passage_catalog(snap, store, [scope], completeness="complete"))
    (hit,) = index.search("maintenance log").hits
    assert hit.text_terms == ("log", "maintenance") and hit.text_phrase
    assert hit.passage.text == text
    assert index.search("mainte\u00adnance").hits[0].text_terms == ("maintenance",)
    assert index.search("pump house vent").hits[0].text_phrase
    assert index.search("pumphouse").total == 0
