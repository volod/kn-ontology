"""Snapshot identity, replay, and the delta between consecutive and distant snapshots."""

import hashlib
from dataclasses import replace

import pytest

from kn_ontology.contracts.snapshot import ProvenanceEntry, SourceSnapshot
from kn_ontology.snapshot.build import (
    SnapshotError,
    SourceArtifact,
    SourceInput,
    build_snapshot,
    compare_snapshots,
    snapshot_bytes,
    source_revision,
)
from kn_ontology.testing.snapshots import (
    PLANTED_COLLECTION,
    PRIMARY_SOURCE_ID,
    SECONDARY_SOURCE_ID,
    planted_snapshot_inputs,
)

CITATION = "Anon. (2020). Probes. Example Press."
PROVENANCE = (
    ProvenanceEntry(kind="profile", name="core", version="1.0.0"),
    ProvenanceEntry(kind="extractor", name="markdown", version="2"),
    ProvenanceEntry(kind="review", name="taxonomy-decisions", sha256="0" * 64),
)


def _first() -> SourceSnapshot:
    return build_snapshot(PLANTED_COLLECTION, planted_snapshot_inputs(), provenance=PROVENANCE)


def _kinds(snapshot: SourceSnapshot) -> dict[str, str]:
    return {row.source_id: row.kind for row in snapshot.changes}


def _source(snapshot: SourceSnapshot, source_id: str) -> object:
    return next(row for row in snapshot.sources if row.source_id == source_id)


def test_replay_and_reordered_inputs_reproduce_the_manifest_bytes() -> None:
    first = _first()
    reordered = tuple(
        replace(row, artifacts=row.artifacts[::-1]) for row in planted_snapshot_inputs()[::-1]
    )
    replayed = build_snapshot(PLANTED_COLLECTION, reordered, provenance=PROVENANCE[::-1])
    assert snapshot_bytes(replayed) == snapshot_bytes(first) == snapshot_bytes(_first())
    assert set(_kinds(first).values()) == {"added"} and not first.retired
    assert [row.kind for row in first.provenance] == ["extractor", "profile", "review"]


def test_one_edit_creates_one_revision_and_records_the_previous_one() -> None:
    first = _first()
    second = build_snapshot(PLANTED_COLLECTION, planted_snapshot_inputs(revised=True), base=first)
    (change,) = second.changes
    assert change.source_id == PRIMARY_SOURCE_ID and change.kind == "revised"
    before = {row.source_id: row.revision_id for row in first.sources}
    after = {row.source_id: row.revision_id for row in second.sources}
    assert change.previous_revision_id == before[PRIMARY_SOURCE_ID] != after[PRIMARY_SOURCE_ID]
    assert before[SECONDARY_SOURCE_ID] == after[SECONDARY_SOURCE_ID]
    assert second.base == first.snapshot_id


def test_a_changed_citation_alone_is_a_metadata_update_with_no_revision() -> None:
    first = build_snapshot(
        PLANTED_COLLECTION, planted_snapshot_inputs(citations={PRIMARY_SOURCE_ID: CITATION})
    )
    cited = planted_snapshot_inputs(citations={PRIMARY_SOURCE_ID: CITATION + " 2nd ed."})
    second = build_snapshot(PLANTED_COLLECTION, cited, base=first)
    (change,) = second.changes
    assert change.kind == "metadata" and change.revision_id == change.previous_revision_id
    assert [row.revision_id for row in second.sources] == [row.revision_id for row in first.sources]
    assert [row.content_sha256 for row in second.sources] == [
        row.content_sha256 for row in first.sources
    ]
    unchanged = build_snapshot(PLANTED_COLLECTION, cited, base=second)
    assert unchanged.changes == [] and unchanged.sources == second.sources


def test_withdrawal_partial_refresh_and_complete_absence_differ() -> None:
    first = _first()
    primary, _ = planted_snapshot_inputs(revised=True)
    partial = build_snapshot(PLANTED_COLLECTION, [primary], base=first, completeness="partial")
    assert _kinds(partial) == {PRIMARY_SOURCE_ID: "revised", SECONDARY_SOURCE_ID: "unrefreshed"}
    carried = next(row for row in partial.sources if row.source_id == SECONDARY_SOURCE_ID)
    assert not carried.refreshed and not partial.retired

    withdrawn = build_snapshot(
        PLANTED_COLLECTION,
        [primary],
        base=first,
        completeness="partial",
        withdrawn=[SECONDARY_SOURCE_ID],
    )
    assert _kinds(withdrawn)[SECONDARY_SOURCE_ID] == "withdrawn"
    assert [row.source_id for row in withdrawn.sources] == [PRIMARY_SOURCE_ID]
    (tombstone,) = withdrawn.retired
    assert tombstone.reason == "withdrawn" and tombstone.revision_id == carried.revision_id

    complete = build_snapshot(PLANTED_COLLECTION, [primary], base=first)
    assert _kinds(complete)[SECONDARY_SOURCE_ID] == "retired"
    assert [row.reason for row in complete.retired] == ["retired"]
    assert len({partial.snapshot_id, withdrawn.snapshot_id, complete.snapshot_id}) == 3


def test_a_retired_source_returns_as_an_addition() -> None:
    primary, secondary = planted_snapshot_inputs()
    retired = build_snapshot(PLANTED_COLLECTION, [primary], base=_first())
    back = build_snapshot(PLANTED_COLLECTION, [secondary], base=retired, completeness="partial")
    assert _kinds(back) == {PRIMARY_SOURCE_ID: "unrefreshed", SECONDARY_SOURCE_ID: "added"}
    assert back.retired == []


def test_distant_snapshots_compare_and_consecutive_ones_match_their_changes() -> None:
    first = _first()
    primary, _ = planted_snapshot_inputs(revised=True)
    second = build_snapshot(PLANTED_COLLECTION, [primary], base=first, completeness="partial")
    third = build_snapshot(
        PLANTED_COLLECTION, [primary], base=second, withdrawn=[SECONDARY_SOURCE_ID]
    )
    assert compare_snapshots(second, third) == third.changes
    assert compare_snapshots(None, first) == first.changes
    distant = {row.source_id: row.kind for row in compare_snapshots(first, third)}
    assert distant == {PRIMARY_SOURCE_ID: "revised", SECONDARY_SOURCE_ID: "withdrawn"}
    other = build_snapshot("planted:other", planted_snapshot_inputs())
    with pytest.raises(SnapshotError, match="not comparable"):
        compare_snapshots(first, other)


def test_artifact_digests_are_checked() -> None:
    data = b"text\n"
    good = SourceArtifact("passages/a.md", data, hashlib.sha256(data).hexdigest())
    assert source_revision(SourceInput("planted:a", (good,))).artifacts[0].size == len(data)
    with pytest.raises(SnapshotError, match="invalid SHA-256"):
        source_revision(SourceInput("planted:a", (replace(good, sha256="ABC"),)))
    with pytest.raises(SnapshotError, match="bytes differ from the digest"):
        source_revision(SourceInput("planted:a", (replace(good, data=b"edited\n"),)))


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (SourceInput("planted:a", ()), "artifacts"),
        (SourceInput("Planted:A", (SourceArtifact("a.md", b"x"),)), "source_id"),
        (SourceInput("planted:a", (SourceArtifact("../a.md", b"x"),)), "path"),
        (SourceInput("planted:a", (SourceArtifact("a.md", b"x"),) * 2), "duplicate artifact"),
        (SourceInput("planted:a", (SourceArtifact("a.md", b"x"),), " cited"), "citation"),
    ],
)
def test_invalid_sources_are_refused(source: SourceInput, message: str) -> None:
    with pytest.raises(SnapshotError, match=message):
        source_revision(source)


def test_duplicate_keys_unknown_withdrawals_and_foreign_bases_are_refused() -> None:
    first = _first()
    primary, secondary = planted_snapshot_inputs()
    with pytest.raises(SnapshotError, match="duplicate source key: planted:pulse"):
        build_snapshot(PLANTED_COLLECTION, [primary, secondary, primary])
    with pytest.raises(SnapshotError, match="duplicate provenance"):
        build_snapshot(PLANTED_COLLECTION, [primary], provenance=PROVENANCE[:1] * 2)
    with pytest.raises(SnapshotError, match="not in the base"):
        build_snapshot(PLANTED_COLLECTION, [primary], withdrawn=["planted:missing"])
    with pytest.raises(SnapshotError, match="both refresh and withdraw"):
        build_snapshot(PLANTED_COLLECTION, [primary], base=first, withdrawn=[PRIMARY_SOURCE_ID])
    with pytest.raises(SnapshotError, match="belongs to collection"):
        build_snapshot("planted:other", [primary], base=first)
    with pytest.raises(SnapshotError, match="collection"):
        build_snapshot("Not a collection", [primary])
