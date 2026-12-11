"""Exercise the planted passage index and write the acceptance evidence under --out."""

import argparse
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import TypeAdapter

from kn_ontology.anchors.resolve import ArtifactReader, EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import EvidenceAnchor, TextEvidence
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.passages import Passage, PassageCatalog, SourcePassages
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.passages.search import PassageIndex, PassageSearchResult
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.passages import (
    MISSING,
    NOTES,
    PULSE,
    PULSE_ALIASES,
    THERMAL,
    WITHHELD,
    WITHHELD_ALIAS,
    WITHHELD_TOKEN,
    planted_passages,
    reverse_documents,
    reverse_scope,
    withheld_span,
)
from kn_ontology.testing.snapshots import PLANTED_COLLECTION

LOGGER = logging.getLogger(__name__)
RESULT_SCHEMA = TypeAdapter(dict[str, PassageSearchResult])


@dataclass
class ReadTracker:
    reader: ArtifactReader
    reads: list[tuple[str, str]] = field(default_factory=list)

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        self.reads.append((revision.source_id, path))
        return self.reader.artifact(revision, path)


@dataclass(frozen=True, slots=True)
class _Corpus:
    publisher: LocalSnapshotPublisher
    initial: PassageCatalog
    snapshot: SourceSnapshot
    scope: Sequence[SourcePassages]


def _publish(root: Path, *, reordered: bool = False) -> _Corpus:
    publisher = LocalSnapshotPublisher(root)
    first = planted_passages()
    documents = reverse_documents if reordered else list
    scope = reverse_scope if reordered else list
    initial_snapshot = publisher.publish(PLANTED_COLLECTION, documents(first.documents))
    initial = build_passage_catalog(
        initial_snapshot, publisher, scope(first.scope(initial_snapshot)), completeness="complete"
    )
    revised = planted_passages(revised=True)
    edits = [row for row in revised.documents if row.source_id in {PULSE, THERMAL}]
    snapshot = publisher.publish(PLANTED_COLLECTION, documents(edits), completeness="partial")
    return _Corpus(publisher, initial, snapshot, scope(revised.scope(snapshot, missing=True)))


def _build(corpus: _Corpus, reuse: PassageCatalog | None = None) -> PassageCatalog:
    return build_passage_catalog(
        corpus.snapshot, corpus.publisher, corpus.scope, completeness="complete", reuse=reuse
    )


def _passages(catalog: PassageCatalog) -> dict[tuple[str, str], Passage]:
    return {
        (partition.source_id, passage.key): passage
        for partition in catalog.partitions
        for passage in partition.passages
    }


def _identities_match(initial: PassageCatalog, current: PassageCatalog) -> bool:
    before, after = _passages(initial), _passages(current)
    retained, revised = (PULSE, "intro"), (PULSE, "setting")
    return (
        before.keys() == after.keys()
        and all(before[key].passage_id == after[key].passage_id for key in before)
        and before[retained].reference != after[retained].reference
        and before[retained].passage_revision_id == after[retained].passage_revision_id
        and before[revised].passage_revision_id != after[revised].passage_revision_id
        and after[revised].text == "Gain is set to three."
    )


def _exact_anchors(catalog: PassageCatalog, publisher: LocalSnapshotPublisher) -> bool:
    resolver = EvidenceResolver(
        publisher.history(), publisher, {"text": TextResolver()}, lambda _: True
    )
    for row in _passages(catalog).values():
        anchor = resolver.resolve(row.reference)
        if (
            not isinstance(anchor, EvidenceAnchor)
            or not isinstance(anchor.evidence, TextEvidence)
            or not anchor.current
            or row.text != anchor.evidence.text
        ):
            return False
    return True


def _queries(catalog: PassageCatalog) -> dict[str, PassageSearchResult]:
    index = PassageIndex(catalog)
    return {
        "original": index.search("PULSE probe"),
        "french-alias": index.search(PULSE_ALIASES[0]),
        "ukrainian-alias": index.search(PULSE_ALIASES[1]),
        "same-label": index.search("sensor", limit=1),
        "nested": index.search("oscillator drifts"),
        "language": index.search("cafe\u0301", languages=("FR",)),
        "source": index.search("probe", source_ids=(THERMAL,)),
        "withheld": index.search(f"{WITHHELD_TOKEN} {WITHHELD_ALIAS}"),
    }


def _queries_match(results: dict[str, PassageSearchResult]) -> bool:
    identities = {
        name: (result.hits[0].passage.reference.source_id, result.hits[0].passage.key)
        for name, result in results.items()
        if result.hits
    }
    return identities == {
        "original": (PULSE, "intro"),
        "french-alias": (PULSE, "intro"),
        "ukrainian-alias": (PULSE, "intro"),
        "same-label": (PULSE, "label"),
        "nested": (PULSE, "trouble"),
        "language": (NOTES, "cafe"),
        "source": (THERMAL, "intro"),
    } and all(
        [(match.alias.label, match.exact) for match in results[name].hits[0].matched_aliases]
        == [(label, True)]
        for name, label in zip(("french-alias", "ukrainian-alias"), PULSE_ALIASES, strict=True)
    )


def _scope_matches(results: dict[str, PassageSearchResult]) -> bool:
    overall = results["same-label"]
    scoped = results["source"]
    by_language = results["language"]
    return (
        (overall.total, overall.source_count, overall.passage_count) == (2, 3, 8)
        and overall.completeness == "partial"
        and {(row.source_id, row.code) for row in overall.diagnostics}
        == {(NOTES, "unrefreshed"), (MISSING, "missing-input")}
        and (scoped.total, scoped.source_count, scoped.passage_count) == (1, 1, 2)
        and not scoped.diagnostics
        and scoped.completeness == "complete"
        and (by_language.total, by_language.source_count, by_language.passage_count) == (1, 1, 1)
        and results["withheld"].total == 0
    )


def _tighter_catalog(corpus: _Corpus) -> PassageCatalog:
    extra = withheld_span(corpus.snapshot, planted_passages(revised=True))
    wider = [extra if row.source_id == PULSE else row for row in corpus.scope]
    broad = build_passage_catalog(corpus.snapshot, corpus.publisher, wider, completeness="complete")
    return _build(corpus, reuse=broad)


def run(out: Path) -> dict[str, object]:
    corpus = _publish(out / "store")
    replay = _publish(out / "replay", reordered=True)
    clean = _build(corpus)
    track = ReadTracker(corpus.publisher)
    reused = build_passage_catalog(
        corpus.snapshot, track, corpus.scope, completeness="complete", reuse=corpus.initial
    )
    rebuilt = _build(replay, reuse=replay.initial)
    results = _queries(clean)
    catalog_data = catalog_bytes(clean)
    result_data = json_bytes(RESULT_SCHEMA.dump_python(results, mode="json"))
    checks = {
        "queries_match": _queries_match(results),
        "anchors_match": _exact_anchors(clean, corpus.publisher),
        "scoped_counts_and_diagnostics_match": _scope_matches(results),
        "retained_and_revised_identity_match": _identities_match(corpus.initial, clean),
        "reused_identical": catalog_bytes(reused) == catalog_data and _queries(reused) == results,
        "unchanged_partitions_skipped": [source for source, _ in track.reads] == [PULSE],
        "replay_identical": catalog_bytes(corpus.initial) == catalog_bytes(replay.initial)
        and catalog_bytes(rebuilt) == catalog_data
        and _queries(rebuilt) == results,
        "scope_reduction_identical": catalog_bytes(_tighter_catalog(corpus)) == catalog_data,
        "withheld_absent": all(
            token.encode("ascii") not in catalog_data + result_data
            for token in (WITHHELD, WITHHELD_TOKEN, WITHHELD_ALIAS)
        ),
    }
    report = {"passed": all(checks.values()), "snapshot_id": clean.snapshot_id, "checks": checks}
    (out / "initial.json").write_bytes(catalog_bytes(corpus.initial))
    (out / "catalog.json").write_bytes(catalog_data)
    (out / "queries.json").write_bytes(result_data)
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new folder for stores and reports")
    out = parser.parse_args().out
    if out.exists() and any(out.iterdir()):
        LOGGER.error("Output folder is not empty: %s", out)
        return 1
    report = run(out)
    LOGGER.info("Wrote %s", out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
