"""Compare a full catalog build with reusing unchanged partitions for one added source."""

import tracemalloc
from collections.abc import Callable, Sequence
from statistics import median
from time import perf_counter_ns

from kn_ontology.anchors.resolve import ArtifactReader
from kn_ontology.contracts.passages import PassageCatalog, SourcePassages
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot
from kn_ontology.devtools.nadra.cases import QUESTIONS, TRIAGE
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.passages.search import PassageIndex

ROUNDS = 7


class CountedReader:
    def __init__(self, reader: ArtifactReader) -> None:
        self.reader = reader
        self.reads: list[tuple[str, str]] = []

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        self.reads.append((revision.source_id, path))
        return self.reader.artifact(revision, path)


def _timing(build: Callable[[], PassageIndex]) -> int:
    start = perf_counter_ns()
    index = build()
    elapsed = perf_counter_ns() - start
    del index
    return elapsed


def _peak(build: Callable[[], PassageIndex]) -> int:
    tracemalloc.start()
    try:
        index = build()
        _, peak = tracemalloc.get_traced_memory()
        # Keep the completed index live through the measurement.
        del index
        return peak
    finally:
        tracemalloc.stop()


def measure(
    snapshot: SourceSnapshot,
    reader: ArtifactReader,
    scope: Sequence[SourcePassages],
    prior: PassageCatalog,
) -> tuple[PassageCatalog, dict[str, object], bool]:
    """Measure complete index builds on identical input, with and without trusted reuse."""

    def build(open_artifact: ArtifactReader, reuse: PassageCatalog | None) -> PassageIndex:
        return PassageIndex(
            build_passage_catalog(
                snapshot, open_artifact, scope, completeness="complete", reuse=reuse
            )
        )

    full_reader, reuse_reader = CountedReader(reader), CountedReader(reader)
    full, updated = build(full_reader, None), build(reuse_reader, prior)
    builds = {
        "full": lambda: build(reader, None),
        "one_source_update": lambda: build(reader, prior),
    }
    samples: dict[str, list[int]] = {key: [] for key in builds}
    for round_no in range(ROUNDS):
        pairs = list(builds.items())
        for key, operation in pairs if round_no % 2 == 0 else reversed(pairs):
            samples[key].append(_timing(operation))
    report = {
        "timed_rounds_per_mode": ROUNDS,
        "scope_sources": len(scope),
        "scope_passages": sum(len(row.passages) for row in scope),
        "rebuilt_sources": sorted({source for source, _ in reuse_reader.reads}),
        "indexed_utf8_span_bytes": sum(
            len(row.text.encode("utf-8"))
            for part in updated.catalog.partitions
            for row in part.passages
        ),
        "measurement": (
            "Catalog and lexical index build on already published sources with warm file cache. "
            "Memory is peak traced Python allocations in separate runs."
        ),
        "full": _results(samples["full"], builds["full"], full_reader),
        "one_source_update": _results(
            samples["one_source_update"], builds["one_source_update"], reuse_reader
        ),
    }
    queries = {row.query for row in QUESTIONS} | {row.question.query for row in TRIAGE}
    exact_rebuild = catalog_bytes(full.catalog) == catalog_bytes(updated.catalog) and all(
        full.search(query) == updated.search(query) for query in queries
    )
    return updated.catalog, report, exact_rebuild


def _results(
    samples: list[int], build: Callable[[], PassageIndex], reader: CountedReader
) -> dict[str, object]:
    return {
        "elapsed_samples_ns": samples,
        "median_elapsed_ns": median(samples),
        "peak_traced_bytes": _peak(build),
        "artifact_reads": reader.reads,
    }
