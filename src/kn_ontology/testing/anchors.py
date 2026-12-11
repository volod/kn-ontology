"""In-memory transcript, frame-time, and record sources for exercising evidence references.

The recording and the scene are synthetic placeholder bytes. Their streams, with each timebase
and length, live in `planted_streams`, as a producer's media catalog would hold them. A transcript
turn yields two references: its exact text span in ``transcript.txt``, and its interval of the
recording in milliseconds. The plan source holds JSON records keyed by ``id`` and a restricted
artifact that `planted_policy` refuses.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from kn_ontology.anchors.resolve import AnchorTarget, SelectorResolver
from kn_ontology.anchors.selectors import (
    MediaResolver,
    MediaStream,
    RecordResolver,
    TextResolver,
    json_records,
)
from kn_ontology.contracts.anchors import (
    EvidenceReference,
    MediaSelector,
    RecordSelector,
    TextSelector,
    Timebase,
)
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.snapshot import SourceRevision
from kn_ontology.snapshot.build import SourceArtifact, SourceInput

SESSION_SOURCE_ID = "planted:session"
SCENE_SOURCE_ID = "planted:scene"
PLAN_SOURCE_ID = "planted:plan"
TRANSCRIPT = "transcript.txt"
RECORDING = "recording.wav"
SCENE = "scene.mp4"
RECORDS = "records.json"
RESTRICTED = "restricted.json"
RECORD_KEY = "id"
MILLISECONDS = Timebase(numerator=1, denominator=1000)
AUDIO_RATE = Timebase(numerator=1, denominator=48000)
FRAME_RATE = Timebase(numerator=1, denominator=30)
# Length of the recording and the scene, in seconds.
RECORDING_SECONDS = 30
SCENE_SECONDS = 10
# A stream the producer catalogs without a timebase: its intervals cannot be converted.
UNTIMED_STREAM = "data:0"


@dataclass(frozen=True, slots=True)
class TranscriptTurn:
    """One speaker turn and its interval of the recording, in milliseconds."""

    speaker: str
    start_ms: int
    end_ms: int
    text: str


TURNS = (
    TranscriptTurn("Ana", 0, 4200, "We should use the pulse probe."),
    TranscriptTurn("Ben", 4200, 9800, "The thermal probe is cheaper."),
    TranscriptTurn("Ana", 9800, 15500, "Then we decide on the thermal probe."),
)
PLAN_RECORDS = (
    {RECORD_KEY: "task-1", "resource": "excavator", "hours": 6, "status": "planned"},
    {RECORD_KEY: "task-2", "resource": "truck", "hours": 2.5, "status": "observed"},
    {"resource": "crane", "hours": 1},
)


def transcript_text() -> str:
    return "".join(f"{turn.speaker}: {turn.text}\n" for turn in TURNS)


def planted_media_inputs() -> tuple[SourceInput, ...]:
    """A recorded session with its transcript, a video scene, and a plan's records."""
    return (
        SourceInput(
            SESSION_SOURCE_ID,
            (
                SourceArtifact(TRANSCRIPT, transcript_text().encode("utf-8")),
                SourceArtifact(RECORDING, b"synthetic recording placeholder\n"),
            ),
        ),
        SourceInput(SCENE_SOURCE_ID, (SourceArtifact(SCENE, b"synthetic scene placeholder\n"),)),
        SourceInput(
            PLAN_SOURCE_ID,
            (
                SourceArtifact(RECORDS, json_bytes(list(PLAN_RECORDS))),
                SourceArtifact(RESTRICTED, json_bytes([{RECORD_KEY: "secret", "cost": 1}])),
            ),
        ),
    )


def planted_streams(target: AnchorTarget) -> Mapping[str, MediaStream]:
    """The in-memory media catalog: each placeholder artifact's streams."""
    seconds = {RECORDING: RECORDING_SECONDS, SCENE: SCENE_SECONDS}.get(target.reference.artifact)
    if seconds is None:
        return {}
    audio = MediaStream(AUDIO_RATE, seconds * AUDIO_RATE.denominator)
    if target.reference.artifact == RECORDING:
        return {"audio": audio}
    return {
        "video:0": MediaStream(FRAME_RATE, seconds * FRAME_RATE.denominator),
        "audio:0": audio,
        UNTIMED_STREAM: MediaStream(None, seconds),
    }


def planted_resolvers() -> dict[str, SelectorResolver]:
    """A resolver for each selector kind, reading the planted artifacts."""
    return {
        "text": TextResolver(),
        "media": MediaResolver(planted_streams),
        "record": RecordResolver(json_records(RECORD_KEY)),
    }


def planted_policy(reference: EvidenceReference) -> bool:
    """The planted audience: every artifact except the plan's restricted one."""
    return reference.artifact != RESTRICTED


def artifact_reference(
    revision: SourceRevision, path: str, selector: TextSelector | MediaSelector | RecordSelector
) -> EvidenceReference:
    """A reference to ``path`` of ``revision`` with the digest the revision recorded."""
    row = next(item for item in revision.artifacts if item.path == path)
    return EvidenceReference(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        artifact=path,
        artifact_sha256=row.sha256,
        selector=selector,
    )


def turn_references(
    session: SourceRevision, index: int
) -> tuple[EvidenceReference, EvidenceReference]:
    """A turn's exact text span in the transcript, and its interval of the recording."""
    turn = TURNS[index]
    start = sum(len(f"{row.speaker}: {row.text}\n") for row in TURNS[:index])
    start += len(f"{turn.speaker}: ")
    text = TextSelector(kind="text", char_start=start, char_end=start + len(turn.text))
    media = MediaSelector(
        kind="media", stream="audio", timebase=MILLISECONDS, start=turn.start_ms, end=turn.end_ms
    )
    return (
        artifact_reference(session, TRANSCRIPT, text),
        artifact_reference(session, RECORDING, media),
    )
