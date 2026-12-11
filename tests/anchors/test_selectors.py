"""Each selector resolver opens its evidence exactly and refuses what it cannot open."""

from fractions import Fraction

import pytest

from kn_ontology.anchors.resolve import AnchorFailure, AnchorTarget
from kn_ontology.anchors.selectors import (
    MediaResolver,
    MediaStream,
    RecordResolver,
    TextResolver,
    convert_interval,
    json_lines_records,
    json_records,
)
from kn_ontology.contracts.anchors import (
    EvidenceReference,
    MediaEvidence,
    MediaSelector,
    RecordEvidence,
    RecordSelector,
    TextEvidence,
    TextSelector,
    Timebase,
)
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.snapshot.build import SourceArtifact, SourceInput, source_revision

MS = Timebase(numerator=1, denominator=1000)
FRAMES = Timebase(numerator=1, denominator=30)
NTSC = Timebase(numerator=1001, denominator=30000)
SAMPLES = Timebase(numerator=1, denominator=48000)
Selection = TextSelector | MediaSelector | RecordSelector


def _target(data: bytes, selector: Selection, path: str = "a.txt") -> AnchorTarget:
    revision = source_revision(SourceInput("planted:unit", (SourceArtifact(path, data),)))
    reference = EvidenceReference(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        artifact=path,
        artifact_sha256=revision.artifacts[0].sha256,
        selector=selector,
    )
    return AnchorTarget(reference, revision, data)


def _code(call: object) -> str:
    assert callable(call)
    with pytest.raises(AnchorFailure) as caught:
        call()
    return caught.value.code


def _text(start: int, end: int) -> TextSelector:
    return TextSelector(kind="text", char_start=start, char_end=end)


def test_text_spans_count_characters_as_evidence_source_documents_do() -> None:
    text = "Café über probe.\n"
    start = text.index("über")
    target = _target(text.encode("utf-8"), _text(start, start + 4))
    assert TextResolver().resolve(target) == TextEvidence(kind="text", text="über")
    beyond = _target(text.encode("utf-8"), _text(0, len(text) + 1))
    assert _code(lambda: TextResolver().resolve(beyond)) == "out-of-range"
    assert _code(lambda: TextResolver().resolve(_target(b"\xff\xfe", _text(0, 1)))) == (
        "undecodable"
    )


@pytest.mark.parametrize(
    ("interval", "source", "target", "expected"),
    [
        ((2500, 4000), MS, FRAMES, (75, 120)),
        ((2510, 4010), MS, FRAMES, (75, 121)),
        ((75, 120), FRAMES, MS, (2500, 4000)),
        ((0, 1001), MS, NTSC, (0, 30)),
        ((1000, 2000), MS, NTSC, (29, 60)),
        ((30, 60), NTSC, MS, (1001, 2002)),
        ((4200, 9800), MS, SAMPLES, (201600, 470400)),
        ((7, 8), MS, MS, (7, 8)),
    ],
)
def test_intervals_convert_to_the_covering_ticks_of_another_timebase(
    interval: tuple[int, int], source: Timebase, target: Timebase, expected: tuple[int, int]
) -> None:
    start, end = convert_interval(*interval, source, target)
    assert (start, end) == expected
    seconds = Fraction(source.numerator, source.denominator)
    tick = Fraction(target.numerator, target.denominator)
    assert start * tick <= interval[0] * seconds and interval[1] * seconds <= end * tick


def _scene(selector: MediaSelector) -> AnchorTarget:
    return _target(b"scene", selector, "scene.mp4")


def _streams(target: AnchorTarget) -> dict[str, MediaStream]:
    return {"video": MediaStream(FRAMES, 300), "data": MediaStream(None, 10)}


def _media(stream: str, start: int, end: int) -> MediaSelector:
    return MediaSelector(kind="media", stream=stream, timebase=MS, start=start, end=end)


def test_media_resolves_to_the_stream_seek_range_and_refuses_what_it_cannot_place() -> None:
    resolver = MediaResolver(_streams)
    assert resolver.resolve(_scene(_media("video", 9000, 10000))) == MediaEvidence(
        kind="media", stream="video", timebase=FRAMES, start=270, end=300
    )
    assert _code(lambda: resolver.resolve(_scene(_media("video", 9000, 10001)))) == ("out-of-range")
    assert _code(lambda: resolver.resolve(_scene(_media("audio", 0, 1)))) == "unknown-stream"
    assert _code(lambda: resolver.resolve(_scene(_media("data", 0, 1)))) == (
        "stream-without-timebase"
    )


ROWS = [
    {"id": "a", "unit": "h", "hours": 6, "nested": {"x": [1, None]}},
    {"id": "b", "hours": None},
    {"hours": 1},
    {"id": "", "hours": 2},
]


def _records(selector: RecordSelector, rows: object = ROWS) -> AnchorTarget:
    return _target(json_bytes(rows), selector, "records.json")


def _record(key: str, field: str | None = None) -> RecordSelector:
    return RecordSelector(kind="record", key=key, field=field)


def test_records_resolve_by_stable_key_and_field() -> None:
    resolver = RecordResolver(json_records("id"))
    assert resolver.resolve(_records(_record("a", "nested"))).value == {"x": [1, None]}
    assert resolver.resolve(_records(_record("b", "hours"))) == RecordEvidence(
        kind="record", key="b", field="hours", value=None
    )
    assert resolver.resolve(_records(_record("a"))).value == ROWS[0]
    assert _code(lambda: resolver.resolve(_records(_record("c")))) == "unknown-record"
    assert _code(lambda: resolver.resolve(_records(_record("a", "cost")))) == "unknown-field"


@pytest.mark.parametrize(
    ("rows", "code"),
    [
        ([{"id": "a"}, {"id": "a"}], "ambiguous-key"),
        ({"id": "a"}, "undecodable"),
        (["a"], "undecodable"),
    ],
)
def test_record_tables_without_stable_keys_are_refused(rows: object, code: str) -> None:
    resolver = RecordResolver(json_records("id"))
    assert _code(lambda: resolver.resolve(_records(_record("a"), rows))) == code
    broken = _target(b"{not json", _record("a"), "records.json")
    assert _code(lambda: resolver.resolve(broken)) == "undecodable"


def test_json_lines_records_resolve_like_a_json_array() -> None:
    resolver = RecordResolver(json_lines_records("id"))
    lines = b'{"id": "a", "note": "x\xe2\x80\xa8y"}\r\n\n{"id": "b", "hours": null}\n{"hours": 2}\n'
    target = _target(lines, _record("a", "note"), "records.jsonl")
    assert resolver.resolve(target).value == "x\u2028y"
    assert resolver.resolve(_target(lines, _record("b"), "records.jsonl")).value == {
        "id": "b",
        "hours": None,
    }
    assert _code(lambda: resolver.resolve(_target(lines, _record("c"), "r.jsonl"))) == (
        "unknown-record"
    )


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b'{"id": "a"}\n{"id": "a"}\n', "ambiguous-key"),
        (b'{"id": "a"}\n["a"]\n', "undecodable"),
        (b'{"id": "a"}\n{not json\n', "undecodable"),
        (b'{"id": "\xff"}\n', "undecodable"),
    ],
)
def test_json_lines_records_refuse_unkeyable_lines(data: bytes, code: str) -> None:
    resolver = RecordResolver(json_lines_records("id"))
    assert _code(lambda: resolver.resolve(_target(data, _record("a"), "r.jsonl"))) == code


def test_a_resolver_refuses_a_selector_kind_it_does_not_serve() -> None:
    target = _records(_record("a"))
    assert _code(lambda: TextResolver().resolve(target)) == "unknown-selector"
    assert _code(lambda: MediaResolver(_streams).resolve(target)) == "unknown-selector"
    text = _target(b"abc", _text(0, 1))
    assert _code(lambda: RecordResolver(json_records("id")).resolve(text)) == "unknown-selector"
