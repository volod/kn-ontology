from pathlib import Path

import pytest
from pydantic import ValidationError

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.passages import PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.passages.build import build_passage_catalog, catalog_bytes
from kn_ontology.passages.search import PassageIndex
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.passages import PULSE, THERMAL, planted_passages
from kn_ontology.testing.snapshots import PLANTED_COLLECTION


class NeverRead:
    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        pytest.fail(f"unexpected artifact read: {revision.source_id}/{path}")


class UnreadableNote:
    def __init__(self, store: LocalSnapshotPublisher, *, tampered: bool) -> None:
        self.store = store
        self.tampered = tampered

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        if path != "note.txt":
            return self.store.artifact(revision, path)
        if self.tampered:
            return b"SECRET"
        raise PermissionError("producer storage details")


def _spec(path: str, ordinal: int = 0, end: int = 1) -> PassageSpec:
    return PassageSpec(
        document_id="doc",
        key=str(ordinal),
        ordinal=ordinal,
        language="en" if ordinal == 0 else "fr",
        artifact=path,
        selector=TextSelector(kind="text", char_start=0, char_end=end),
    )


@pytest.mark.parametrize("tampered", [False, True])
def test_unreadable_partition_keeps_other_passages_and_retries(
    tmp_path: Path, tampered: bool
) -> None:
    store = LocalSnapshotPublisher(tmp_path)
    source = SourceInput(
        PULSE,
        (
            SourceArtifact("body.md", b"probe"),
            SourceArtifact("note.txt", b"sensor"),
            SourceArtifact("bad.txt", b"\xff"),
        ),
    )
    snapshot = store.publish(PLANTED_COLLECTION, [source])
    scoped = SourcePassages(
        source_id=PULSE,
        revision_id=snapshot.sources[0].revision_id,
        passages=(
            _spec("body.md", end=5),
            _spec("note.txt", 1, end=6),
            _spec("body.md", 2, end=6),
            _spec("bad.txt", 3),
            _spec("missing.txt", 4),
        ),
    )
    failed = build_passage_catalog(
        snapshot, UnreadableNote(store, tampered=tampered), [scoped], completeness="complete"
    )
    unfiltered = PassageIndex(failed).search("probe")
    english = PassageIndex(failed).search("probe", languages=("en",))
    assert unfiltered.completeness == "partial"
    assert [row.code for row in unfiltered.diagnostics] == [
        "artifact-integrity",
        "out-of-range",
        "undecodable",
        "unknown-artifact",
    ]
    assert english.total == english.passage_count == 1
    assert english.completeness == "complete" and not english.diagnostics
    assert unfiltered.hits == english.hits
    assert b"SECRET" not in catalog_bytes(failed)
    assert b"storage details" not in catalog_bytes(failed)

    retried = build_passage_catalog(
        snapshot, store, [scoped], completeness="complete", reuse=failed
    )
    assert [row.code for row in retried.diagnostics] == [
        "out-of-range",
        "undecodable",
        "unknown-artifact",
    ]
    assert PassageIndex(retried).search("sensor").hits[0].passage.text == "sensor"


def test_stale_and_absent_source_inputs_read_nothing(tmp_path: Path) -> None:
    store = LocalSnapshotPublisher(tmp_path)
    initial = planted_passages()
    first = store.publish(PLANTED_COLLECTION, initial.documents)
    older = [row for row in initial.scope(first) if row.source_id in {PULSE, THERMAL}]
    edited = next(row for row in planted_passages(revised=True).documents if row.source_id == PULSE)
    current = store.publish(PLANTED_COLLECTION, [edited])
    catalog = build_passage_catalog(current, NeverRead(), older, completeness="complete")
    assert not catalog.partitions
    result = PassageIndex(catalog).search("sensor")
    assert [(row.source_id, row.code) for row in result.diagnostics] == [
        (PULSE, "stale-revision"),
        (THERMAL, "missing-source"),
    ]
    assert result.completeness == "partial" and result.total == 0


def test_ambiguous_source_inputs_are_refused(tmp_path: Path) -> None:
    fixture = planted_passages()
    store = LocalSnapshotPublisher(tmp_path)
    snap = store.publish(PLANTED_COLLECTION, fixture.documents)
    source = fixture.scope(snap)[0]
    with pytest.raises(ValueError, match="duplicate sources"):
        build_passage_catalog(snap, NeverRead(), [source, source], completeness="complete")
    with pytest.raises(ValidationError, match="duplicate passage keys"):
        SourcePassages(
            source_id=PULSE, revision_id=source.revision_id, passages=(_spec("a"), _spec("b"))
        )
    with pytest.raises(ValidationError, match="duplicate passage ordinals"):
        SourcePassages(
            source_id=PULSE,
            revision_id=source.revision_id,
            passages=(_spec("a"), _spec("b").model_copy(update={"key": "second"})),
        )
    with pytest.raises(ValidationError, match="pinned source revision"):
        SourcePassages(source_id=PULSE, passages=(_spec("a"),))
