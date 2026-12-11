"""Replay the Nadra mixed-corpus pilot and write its scoped views and measurements."""

import argparse
import logging
from dataclasses import asdict
from pathlib import Path

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.evidence import PageLocator
from kn_ontology.contracts.passages import PassageCatalog, PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statement_set import StatementSet
from kn_ontology.coverage.evaluate import evaluate_coverage
from kn_ontology.coverage.review import adjudicate, compare_coverage
from kn_ontology.devtools.nadra.benchmark import measure
from kn_ontology.devtools.nadra.cases import GAP, PROFILE, SCOPE, protocol
from kn_ontology.devtools.nadra.checks import (
    View,
    cross_source_path,
    exact_citations,
    planted_update,
    retains_uncertainty,
    withheld,
)
from kn_ontology.devtools.nadra.curation import DOMAIN, statement_set
from kn_ontology.devtools.nadra.fixture import (
    COLLECTION,
    INITIAL,
    ORCHARD,
    TERRACE,
    TRIAL,
    UNREADABLE_ARTIFACT,
    UPDATED,
    scope,
)
from kn_ontology.devtools.nadra.protocol import compare
from kn_ontology.maps.project import project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

LOGGER = logging.getLogger(__name__)


def _view(snapshot: SourceSnapshot, catalog: PassageCatalog, record: StatementSet) -> View:
    return View(
        snapshot,
        catalog,
        project_knowledge_maps(snapshot, catalog, DOMAIN, record),
        evaluate_coverage(snapshot, catalog, DOMAIN, record, PROFILE, SCOPE),
    )


def _unreadable(spans: tuple[SourcePassages, ...]) -> tuple[SourcePassages, ...]:
    book = next(row for row in spans if row.source_id == ORCHARD)
    bad_page = PassageSpec(
        document_id=book.passages[0].document_id,
        key="unreadable-page",
        section_path=("records",),
        ordinal=len(book.passages),
        language="en",
        artifact=UNREADABLE_ARTIFACT,
        selector=TextSelector(
            kind="text",
            char_start=0,
            char_end=1,
            locators=[
                PageLocator(kind="page", page=len(book.passages) + 1, block_id="unreadable-page")
            ],
        ),
    )
    return tuple(
        row.model_copy(update={"passages": (*row.passages, bad_page)}) if row == book else row
        for row in spans
    )


def _write_view(folder: Path, view: View, spans: tuple[SourcePassages, ...]) -> None:
    folder.mkdir()
    (folder / "catalog.json").write_bytes(catalog_bytes(view.catalog))
    (folder / "coverage.json").write_bytes(json_bytes(view.coverage.model_dump(mode="json")))
    for graph in view.maps():
        (folder / f"{graph.kind}.json").write_bytes(map_json(graph))
        (folder / f"{graph.kind}.md").write_bytes(map_markdown(graph))
    (folder / "passage-inputs.json").write_bytes(
        json_bytes([row.model_dump(mode="json") for row in spans])
    )


def run(out: Path) -> dict[str, object]:
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "protocol.json").write_bytes(json_bytes(protocol()))
    (out / "domain.json").write_bytes(json_bytes(DOMAIN.model_dump(mode="json")))
    (out / "coverage-profile.json").write_bytes(json_bytes(PROFILE.model_dump(mode="json")))

    store = LocalSnapshotPublisher(out / "store")
    inputs = [row.input() for row in UPDATED]
    before = store.publish(COLLECTION, inputs[:-1])
    after = store.publish(COLLECTION, inputs)
    initial_spans, updated_spans = scope(before, INITIAL), scope(after, UPDATED)
    initial_catalog = build_passage_catalog(before, store, initial_spans, completeness="complete")
    updated_catalog, costs, same_build = measure(after, store, updated_spans, initial_catalog)
    original_record, updated_record = statement_set(initial_catalog), statement_set(updated_catalog)
    initial = _view(before, initial_catalog, original_record)
    updated = _view(after, updated_catalog, updated_record)

    narrow_spans = tuple(row for row in initial_spans if row.source_id != TERRACE)
    narrow_catalog = build_passage_catalog(
        before, store, narrow_spans, completeness="complete", reuse=initial_catalog
    )
    narrow = _view(before, narrow_catalog, original_record)
    clean = _view(before, narrow_catalog, statement_set(narrow_catalog))
    unreadable_spans = _unreadable(initial_spans)
    unreadable = _view(
        before,
        build_passage_catalog(
            before, store, unreadable_spans, completeness="complete", reuse=initial_catalog
        ),
        original_record,
    )

    views = {
        "initial": (initial, initial_spans),
        "updated": (updated, updated_spans),
        "withheld-book": (narrow, narrow_spans),
        "unreadable-page": (unreadable, unreadable_spans),
    }
    path = cross_source_path(initial)
    verdict = adjudicate(
        initial.coverage,
        GAP,
        disposition="verified",
        reviewer="nadra:fixture-curator",
        reason="The initial admitted notes record installing the gauge and contain no test result.",
        decided_at="2026-04-08",
    )
    checks = {
        "exact_citations": all(exact_citations(view, store) for view, _ in views.values()),
        "cross_source_path": path is not None,
        "only_planted_gap_closes": planted_update(initial, updated),
        "withheld_book_and_counts": withheld(initial, narrow, clean, store),
        "uncertainty_and_unreadable_page": retains_uncertainty(initial, unreadable),
        "reuse_matches_full": same_build,
        "only_new_source_read_on_update": costs["rebuilt_sources"] == [TRIAL],
    }
    for name, (view, spans) in views.items():
        _write_view(out / name, view, spans)
    for name, record in (("initial", original_record), ("updated", updated_record)):
        (out / name / "statements.json").write_bytes(json_bytes(record.model_dump(mode="json")))
    (out / "gap-review.json").write_bytes(json_bytes(verdict.model_dump(mode="json")))
    (out / "comparison.json").write_bytes(json_bytes(compare(initial.projection, initial.coverage)))
    (out / "index-costs.json").write_bytes(json_bytes(costs))
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "cross_source_path": path,
        "changes": [asdict(row) for row in compare_coverage(initial.coverage, updated.coverage)],
        "snapshots": {name: view.snapshot.snapshot_id for name, (view, _) in views.items()},
    }
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    args = parser.parse_args()
    try:
        report = run(args.out)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
