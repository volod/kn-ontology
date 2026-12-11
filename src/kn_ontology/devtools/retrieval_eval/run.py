"""Compare lexical and reviewed graph retrieval on one frozen synthetic corpus."""

import argparse
import hashlib
import logging
import platform
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from time import perf_counter_ns

from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.devtools.retrieval_eval.fixture import Fixture, Question, build_fixture
from kn_ontology.devtools.retrieval_eval.metrics import Comparison, decision, score, summarize
from kn_ontology.devtools.retrieval_eval.protocol import PROTOCOL, TIMED_ROUNDS, WARMUP_ROUNDS
from kn_ontology.maps.render import map_json
from kn_ontology.maps.retrieval import PASSAGE_LIMIT, ReviewedExpansion, ReviewedPassageHit
from kn_ontology.passages.build import catalog_bytes

LOGGER = logging.getLogger(__name__)

type Search = Callable[[str], tuple[ReviewedPassageHit, ...]]


def _freeze(out: Path, fixture: Fixture) -> dict[str, object]:
    inputs = {
        "catalog.json": catalog_bytes(fixture.projection.index.catalog),
        "topic.json": map_json(fixture.projection.topic),
        "queries.json": json_bytes([asdict(row) for row in fixture.questions]),
    }
    config = {
        **PROTOCOL,
        "snapshot_id": fixture.projection.topic.snapshot_id,
        "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()},
    }
    for name, data in inputs.items():
        (out / name).write_bytes(data)
    (out / "config.json").write_bytes(json_bytes(config))
    return config


def _measure(search: Search, query: str) -> int:
    start = perf_counter_ns()
    search(query)
    return perf_counter_ns() - start


def _timings(
    questions: Sequence[Question], searches: tuple[Search, Search]
) -> tuple[dict[str, list[int]], ...]:
    samples: tuple[dict[str, list[int]], ...] = tuple(
        {row.name: [] for row in questions} for _ in searches
    )
    for round_index in range(WARMUP_ROUNDS + TIMED_ROUNDS):
        order = (0, 1) if round_index % 2 == 0 else (1, 0)
        for row in questions:
            for arm in order:
                elapsed = _measure(searches[arm], row.query)
                if round_index >= WARMUP_ROUNDS:
                    samples[arm][row.name].append(elapsed)

    return samples


def _paired(
    questions: Sequence[Question], baseline: Search, graph: Search, fixture: Fixture
) -> tuple[Comparison, ...]:
    samples = _timings(questions, (baseline, graph))
    return tuple(
        Comparison(
            row,
            score(row, baseline(row.query), fixture.resolver, tuple(samples[0][row.name])),
            score(row, graph(row.query), fixture.resolver, tuple(samples[1][row.name])),
        )
        for row in questions
    )


def _compare(fixture: Fixture, expansion: ReviewedExpansion) -> dict[str, tuple[Comparison, ...]]:
    index = fixture.projection.index

    def baseline(query: str) -> tuple[ReviewedPassageHit, ...]:
        return tuple(
            ReviewedPassageHit(row.passage) for row in index.search(query, limit=PASSAGE_LIMIT).hits
        )

    return {
        split: _paired(
            [row for row in fixture.questions if row.split == split],
            baseline,
            expansion.search,
            fixture,
        )
        for split in ("development", "heldout")
    }


def run(out: Path, *, reverse: bool = False) -> dict[str, object]:
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    started = perf_counter_ns()
    fixture = build_fixture(out / "store", reverse=reverse)
    fixture_setup_ns = perf_counter_ns() - started
    started = perf_counter_ns()
    index = fixture.projection.index
    index_setup_ns = perf_counter_ns() - started
    config = _freeze(out, fixture)

    started = perf_counter_ns()
    expansion = ReviewedExpansion(fixture.projection)
    expansion_setup_ns = perf_counter_ns() - started

    splits = _compare(fixture, expansion)
    gates = decision(splits["heldout"])
    summaries = {
        split: {
            "lexical": summarize([row.lexical for row in rows]),
            "graph": summarize([row.graph for row in rows]),
        }
        for split, rows in splits.items()
    }
    paired = {split: [row.output() for row in rows] for split, rows in splits.items()}
    result = {
        "decision": "adopt-opt-in" if all(gates.values()) else "retain-lexical",
        "gates": gates,
        "snapshot_id": config["snapshot_id"],
        "passages": sum(len(part.passages) for part in index.catalog.partitions),
        "sources": len(index.catalog.partitions),
        "environment": {
            "python": platform.python_version(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "setup_ns": {
            "fixture_and_projection": fixture_setup_ns,
            "lexical_index": index_setup_ns,
            "extra_for_graph": expansion_setup_ns,
        },
        "splits": summaries,
    }
    (out / "paired-results.json").write_bytes(json_bytes(paired))
    (out / "report.json").write_bytes(json_bytes(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    parser.add_argument("--reverse", action="store_true", help="publish sources in reverse order")
    args = parser.parse_args()
    try:
        report = run(args.out, reverse=args.reverse)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("%s. Wrote %s", report["decision"], args.out / "report.json")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
