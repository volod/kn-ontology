"""Publish the planted snapshot sequence twice, reordered, and report whether it replays.

The sequence starts with a complete snapshot of both planted publications, then applies a partial
edit, a citation-only change, a complete build without one source, its return, and an explicit
withdrawal. ``--out DIR`` holds the two stores and ``report.json``.
"""

import argparse
import json
import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from kn_ontology.contracts.snapshot import Completeness, ProvenanceEntry, SourceSnapshot
from kn_ontology.snapshot.build import SourceInput, snapshot_bytes
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.snapshots import (
    PLANTED_COLLECTION,
    PRIMARY_SOURCE_ID,
    SECONDARY_SOURCE_ID,
    planted_snapshot_inputs,
)

LOGGER = logging.getLogger(__name__)
REPORT_NAME = "report.json"
FIRST_CITATION = "Anon. (2020). Thermal probes. Example Press."
SECOND_CITATION = "Anon. (2021). Thermal probes. 2nd ed. Example Press."
PROVENANCE = (ProvenanceEntry(kind="extractor", name="planted-markdown", version="1"),)
BODY = "passages/pulse-body.md"
Reorder = Callable[[Sequence[SourceInput]], list[SourceInput]]


@dataclass(frozen=True)
class Step:
    name: str
    sources: tuple[SourceInput, ...]
    completeness: Completeness = "partial"
    withdrawn: tuple[str, ...] = field(default_factory=tuple)


def steps() -> Iterator[Step]:
    first = planted_snapshot_inputs(citations={SECONDARY_SOURCE_ID: FIRST_CITATION})
    revised, _ = planted_snapshot_inputs(revised=True)
    _, recited = planted_snapshot_inputs(citations={SECONDARY_SOURCE_ID: SECOND_CITATION})
    yield Step("complete-initial", first, "complete")
    yield Step("partial-edit", (revised,))
    yield Step("partial-citation", (recited,))
    yield Step("complete-without-thermal", (revised,), "complete")
    yield Step("partial-return", (recited,))
    yield Step("partial-withdrawal", (), withdrawn=(SECONDARY_SOURCE_ID,))


def publish_all(root: Path, reorder: Reorder) -> list[SourceSnapshot]:
    publisher = LocalSnapshotPublisher(root)
    return [
        publisher.publish(
            PLANTED_COLLECTION,
            reorder(step.sources),
            completeness=step.completeness,
            withdrawn=step.withdrawn,
            provenance=PROVENANCE,
        )
        for step in steps()
    ]


def reversed_inputs(sources: Sequence[SourceInput]) -> list[SourceInput]:
    return [replace(row, artifacts=row.artifacts[::-1]) for row in reversed(sources)]


def report(out: Path) -> dict[str, object]:
    published = publish_all(out / "store", list)
    replayed = publish_all(out / "replay", reversed_inputs)
    publisher = LocalSnapshotPublisher(out / "store")
    first = next(row for row in published[0].sources if row.source_id == PRIMARY_SOURCE_ID)
    return {
        "collection": PLANTED_COLLECTION,
        "steps": [
            {
                "name": step.name,
                "snapshot_id": snapshot.snapshot_id,
                "completeness": snapshot.completeness,
                "view": [row.source_id for row in snapshot.sources],
                "changes": {row.source_id: row.kind for row in snapshot.changes},
                "retired": {row.source_id: row.reason for row in snapshot.retired},
            }
            for step, snapshot in zip(steps(), published, strict=True)
        ],
        "replay_identical": [snapshot_bytes(row) for row in published]
        == [snapshot_bytes(row) for row in replayed],
        "history_length": len(publisher.history()),
        "first_revision_body_readable": publisher.artifact(first, BODY).startswith(b"# Pulse"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new folder for stores and report")
    out = parser.parse_args().out
    if out.exists() and any(out.iterdir()):
        LOGGER.error("Output folder is not empty: %s", out)
        return 1
    result = report(out)
    payload = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    (out / REPORT_NAME).write_text(payload, encoding="ascii")
    LOGGER.info("Wrote %s", out / REPORT_NAME)
    return 0 if result["replay_identical"] and result["first_revision_body_readable"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
