"""Resolve planted evidence references against published snapshots and report each outcome.

The store holds both planted publications and the in-memory session, scene, and plan sources.
The primary publication is then revised and the secondary one withdrawn. Every planted case names
the outcome it expects: evidence, or one diagnostic code. Each ontology evidence span of the
current primary source must open its exact passage. The run repeats in a store published from
reversed inputs, with the references reversed, and compares the bytes. ``--out DIR`` holds the
stores, ``current.json`` and ``retained.json`` (shared evidence), ``diagnostics.json``, and
``report.json``.
"""

import argparse
import json
import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from kn_ontology.anchors.resolve import (
    EvidenceResolver,
    ReferenceInput,
    anchors_bytes,
    diagnostics_bytes,
)
from kn_ontology.anchors.selectors import text_reference
from kn_ontology.contracts.anchors import EvidenceAnchor
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot
from kn_ontology.devtools.anchor_cases import Case, planted_cases
from kn_ontology.devtools.snapshot_replay import reversed_inputs
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.snapshot.build import SourceInput
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing import planted_revised_source
from kn_ontology.testing.anchors import planted_media_inputs, planted_policy, planted_resolvers
from kn_ontology.testing.snapshots import (
    PASSAGES_DIRNAME,
    PLANTED_COLLECTION,
    PRIMARY_SOURCE_ID,
    SECONDARY_SOURCE_ID,
    planted_snapshot_inputs,
)

LOGGER = logging.getLogger(__name__)
REPORT_NAME = "report.json"
CURRENT_NAME = "current.json"
RETAINED_NAME = "retained.json"
DIAGNOSTICS_NAME = "diagnostics.json"
Reorder = Callable[[Sequence[SourceInput]], list[SourceInput]]


@dataclass(frozen=True)
class Outputs:
    current: bytes
    retained: bytes
    diagnostics: bytes


def publish_store(root: Path, reorder: Reorder) -> list[SourceSnapshot]:
    """The initial build, a revised primary source, and the secondary one withdrawn."""
    publisher = LocalSnapshotPublisher(root)
    revised, _ = planted_snapshot_inputs(revised=True)
    publisher.publish(
        PLANTED_COLLECTION, reorder(planted_snapshot_inputs() + planted_media_inputs())
    )
    publisher.publish(PLANTED_COLLECTION, reorder([revised]), completeness="partial")
    publisher.publish(
        PLANTED_COLLECTION, [], completeness="partial", withdrawn=[SECONDARY_SOURCE_ID]
    )
    return publisher.history()


def ontology_references(primary: SourceRevision) -> Iterator[tuple[ReferenceInput, str]]:
    """Each evidence span of the current primary ontology, with the passage it must open."""
    source, claims = planted_revised_source()
    record = assemble_ontology(source, claims)
    texts = {doc.doc_id: doc.text for doc in source.docs}
    spans = [
        *(span for concept in record.concepts for span in concept.evidence),
        *(span for c in record.concepts for alias in c.aliases for span in alias.evidence),
        *(span for relation in record.relationships for span in relation.evidence),
    ]
    for span in spans:
        path = f"{PASSAGES_DIRNAME}/{span.doc_id}"
        expected = texts[span.doc_id][span.char_start : span.char_end]
        yield text_reference(primary, path, span), expected


def resolve_outputs(
    resolver: EvidenceResolver, cases: Sequence[Case], spans: Sequence[ReferenceInput]
) -> Outputs:
    current = resolver.resolve_all([*spans, *(row.reference for row in cases)])
    retained = resolver.resolve_all(
        [row.reference for row in cases if row.historical], allow_historical=True
    )
    diagnostics = [*current.diagnostics, *retained.diagnostics]
    return Outputs(
        anchors_bytes(current.evidence),
        anchors_bytes(retained.evidence),
        diagnostics_bytes(sorted(diagnostics, key=lambda row: row.reference_id)),
    )


def case_rows(resolver: EvidenceResolver, cases: Sequence[Case]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for case in cases:
        outcome = resolver.resolve(case.reference, allow_historical=case.historical)
        found = "evidence" if isinstance(outcome, EvidenceAnchor) else outcome.code
        row: dict[str, object] = {"name": case.name, "expected": case.expected, "outcome": found}
        if isinstance(outcome, EvidenceAnchor):
            row["current"] = outcome.current
            row["evidence"] = outcome.evidence.model_dump(mode="json")
        else:
            row["status"] = outcome.status
        row["matches"] = found == case.expected
        rows.append(row)
    return rows


def report(out: Path) -> dict[str, object]:
    history = publish_store(out / "store", list)
    publisher = LocalSnapshotPublisher(out / "store")
    resolver = EvidenceResolver(history, publisher, planted_resolvers(), planted_policy)
    cases = planted_cases(history)
    primary = next(row for row in history[0].sources if row.source_id == PRIMARY_SOURCE_ID)
    spans = list(ontology_references(primary))
    exact = [_opens(resolver, reference, text) for reference, text in spans]
    outputs = resolve_outputs(resolver, cases, [reference for reference, _ in spans])

    replay_root = out / "replay"
    replay_history = publish_store(replay_root, reversed_inputs)
    replayer = EvidenceResolver(
        replay_history, LocalSnapshotPublisher(replay_root), planted_resolvers(), planted_policy
    )
    replayed = resolve_outputs(replayer, cases[::-1], [reference for reference, _ in spans][::-1])
    (out / CURRENT_NAME).write_bytes(outputs.current)
    (out / RETAINED_NAME).write_bytes(outputs.retained)
    (out / DIAGNOSTICS_NAME).write_bytes(outputs.diagnostics)
    rows = case_rows(resolver, cases)
    return {
        "collection": PLANTED_COLLECTION,
        "snapshot_id": history[0].snapshot_id,
        "cases": rows,
        "all_cases_match": all(row["matches"] for row in rows),
        "ontology_spans": len(spans),
        "ontology_spans_exact": all(exact),
        "replay_identical": outputs == replayed,
    }


def _opens(resolver: EvidenceResolver, reference: ReferenceInput, text: str) -> bool:
    outcome = resolver.resolve(reference)
    return isinstance(outcome, EvidenceAnchor) and outcome.evidence.model_dump().get("text") == text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new folder for stores and report")
    out = parser.parse_args().out
    if out.exists() and any(out.iterdir()):
        LOGGER.error("Output folder is not empty: %s", out)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    result = report(out)
    payload = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    (out / REPORT_NAME).write_text(payload, encoding="ascii")
    LOGGER.info("Wrote %s", out / REPORT_NAME)
    passed = result["all_cases_match"] and result["ontology_spans_exact"]
    return 0 if passed and result["replay_identical"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
