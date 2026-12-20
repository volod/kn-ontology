"""The planted evidence references and the outcome each one must produce.

Every reference names a revision of the planted store that `anchor_resolution` publishes: both
planted publications and the session, scene, and plan sources, then a revised primary source,
then the secondary source withdrawn. ``expected`` is ``evidence`` or one diagnostic code.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from kn_ontology.anchors.resolve import ReferenceInput
from kn_ontology.contracts.anchors import (
    EvidenceReference,
    MediaSelector,
    RecordSelector,
    TextSelector,
)
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot, revision_id
from kn_ontology.testing.anchors import (
    MILLISECONDS,
    PLAN_SOURCE_ID,
    RECORDS,
    RESTRICTED,
    SCENE,
    SCENE_SOURCE_ID,
    SESSION_SOURCE_ID,
    UNTIMED_STREAM,
    artifact_reference,
    turn_references,
)
from kn_ontology.testing.snapshots import PRIMARY_SOURCE_ID, SECONDARY_SOURCE_ID

EVIDENCE = "evidence"
PRIMARY_BODY = "passages/pulse-body.md"
PRIMARY_GLOSSARY = "passages/pulse-glossary.md"
SECONDARY_BODY = "passages/thermal-body.md"
# The sentence the revision appends to the primary body, and the first line of every revision.
REVISED_SENTENCE = "Pulse probe is a type of Timing module."
HEADING = "# Pulse probe"
# A well-formed revision key that no snapshot records.
UNRECORDED_REVISION = revision_id("planted:unrecorded", "0" * 64)


@dataclass(frozen=True)
class Case:
    name: str
    reference: ReferenceInput
    expected: str
    historical: bool = False


def planted_cases(history: Sequence[SourceSnapshot]) -> list[Case]:
    """Every planted case, given the store's history, newest snapshot first."""
    return [*_passage_cases(history), *_media_cases(history[0]), *_record_cases(history[0])]


def _revision(snapshot: SourceSnapshot, source_id: str) -> SourceRevision:
    rows = (*snapshot.sources, *snapshot.retired)
    return next(row for row in rows if row.source_id == source_id)


def _text(start: int, end: int) -> TextSelector:
    return TextSelector(kind="text", char_start=start, char_end=end)


def _media(stream: str, start: int, end: int) -> MediaSelector:
    return MediaSelector(kind="media", stream=stream, timebase=MILLISECONDS, start=start, end=end)


def _record(key: str, field: str | None = None) -> RecordSelector:
    return RecordSelector(kind="record", key=key, field=field)


def _edited(reference: EvidenceReference, **changes: object) -> dict[str, object]:
    """The reference's JSON object with some fields replaced, as an exchanged payload."""
    return {**reference.model_dump(mode="json"), **changes}


def _passage_cases(history: Sequence[SourceSnapshot]) -> Iterator[Case]:
    newest, oldest = history[0], history[-1]
    primary = _revision(newest, PRIMARY_SOURCE_ID)
    previous = _revision(oldest, PRIMARY_SOURCE_ID)
    body_end = next(row.size for row in primary.artifacts if row.path == PRIMARY_BODY)
    added = body_end - len(REVISED_SENTENCE) - 1
    current = artifact_reference(primary, PRIMARY_BODY, _text(added, added + len(REVISED_SENTENCE)))
    old = artifact_reference(previous, PRIMARY_BODY, _text(0, len(HEADING)))
    withdrawn = artifact_reference(
        _revision(newest, SECONDARY_SOURCE_ID), SECONDARY_BODY, _text(0, 13)
    )
    glossary = next(row.sha256 for row in primary.artifacts if row.path == PRIMARY_GLOSSARY)
    yield Case("passage-current", current, EVIDENCE)
    yield Case("passage-superseded", old, "superseded-revision")
    yield Case("passage-retained", old, EVIDENCE, historical=True)
    yield Case("passage-withdrawn", withdrawn, "withdrawn-source")
    yield Case("passage-withdrawn-retained", withdrawn, EVIDENCE, historical=True)
    yield Case(
        "passage-out-of-range",
        artifact_reference(primary, PRIMARY_BODY, _text(0, body_end + 5)),
        "out-of-range",
    )
    yield Case(
        "passage-wrong-digest", _edited(current, artifact_sha256=glossary), "digest-mismatch"
    )
    yield Case(
        "passage-unknown-revision",
        _edited(current, revision_id=UNRECORDED_REVISION),
        "unknown-revision",
    )
    yield Case(
        "passage-unknown-source", _edited(current, source_id="planted:absent"), "unknown-source"
    )
    yield Case(
        "passage-unknown-artifact",
        _edited(current, artifact="passages/absent.md"),
        "unknown-artifact",
    )
    yield Case(
        "passage-empty-span",
        _edited(current, selector={"kind": "text", "char_start": 5, "char_end": 5}),
        "malformed-reference",
    )


def _media_cases(snapshot: SourceSnapshot) -> Iterator[Case]:
    text, recording = turn_references(_revision(snapshot, SESSION_SOURCE_ID), 1)
    scene = _revision(snapshot, SCENE_SOURCE_ID)

    def at(selector: MediaSelector) -> EvidenceReference:
        return artifact_reference(scene, SCENE, selector)

    frames = at(_media("video:0", 2510, 4010))
    untimed: Mapping[str, object] = {"kind": "media", "stream": "video:0", "start": 0, "end": 10}
    yield Case("transcript-turn-text", text, EVIDENCE)
    yield Case("transcript-turn-recording", recording, EVIDENCE)
    yield Case("scene-frames", frames, EVIDENCE)
    yield Case("scene-out-of-range", at(_media("video:0", 9000, 10001)), "out-of-range")
    yield Case("scene-unknown-stream", at(_media("video:1", 0, 1000)), "unknown-stream")
    yield Case(
        "scene-untimed-stream", at(_media(UNTIMED_STREAM, 0, 1000)), "stream-without-timebase"
    )
    yield Case(
        "scene-missing-timebase", _edited(frames, selector=dict(untimed)), "missing-timebase"
    )
    yield Case(
        "scene-unknown-selector",
        _edited(frames, selector={"kind": "region", "x": 0, "y": 0}),
        "unknown-selector",
    )


def _record_cases(snapshot: SourceSnapshot) -> Iterator[Case]:
    plan = _revision(snapshot, PLAN_SOURCE_ID)

    def at(selector: RecordSelector, path: str = RECORDS) -> EvidenceReference:
        return artifact_reference(plan, path, selector)

    yield Case("record-field", at(_record("task-2", "hours")), EVIDENCE)
    yield Case("record-whole", at(_record("task-1")), EVIDENCE)
    yield Case("record-unknown-key", at(_record("task-9")), "unknown-record")
    yield Case("record-unknown-field", at(_record("task-1", "cost")), "unknown-field")
    yield Case("record-restricted", at(_record("secret"), RESTRICTED), "access-denied")
