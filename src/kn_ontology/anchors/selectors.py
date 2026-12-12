"""Reference resolvers for the three selector kinds.

- **Text** counts characters of the UTF-8 artifact as an `EvidenceSource` document counts them, so
  an existing `EvidenceSpan` becomes a reference with `text_reference` and opens the same passage.
- **Media** converts the selector's interval to the stream's own timebase. The start rounds down
  and the end rounds up, so the returned seek range covers the whole selected interval. The
  producer's stream catalog says which streams an artifact holds, with their timebase and length.
- **Record** finds one record by its stable producer key in the table the producer's record
  catalog reads from the artifact; `json_records` reads a JSON array of objects and
  `json_lines_records` reads one object per line.
"""

import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from pydantic import JsonValue

from kn_ontology.anchors.resolve import AnchorFailure, AnchorTarget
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
from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.snapshot import SourceRevision


@dataclass(frozen=True, slots=True)
class MediaStream:
    """A stream's own timebase, or None when the producer has none, and its length in ticks."""

    timebase: Timebase | None
    duration: int


# The streams of a target artifact by stream ID, as the producer knows them.
StreamCatalog = Callable[[AnchorTarget], Mapping[str, MediaStream]]
# The records of a target artifact by stable key; each record maps field names to JSON values.
RecordTable = Mapping[str, Mapping[str, JsonValue]]
RecordCatalog = Callable[[AnchorTarget], RecordTable]


def text_reference(revision: SourceRevision, path: str, span: EvidenceSpan) -> EvidenceReference:
    """The reference that opens an evidence span's passage in one artifact of a revision."""
    row = next((item for item in revision.artifacts if item.path == path), None)
    if row is None:
        raise ValueError(f"{revision.revision_id} has no artifact {path}")
    return EvidenceReference(
        source_id=revision.source_id,
        revision_id=revision.revision_id,
        artifact=path,
        artifact_sha256=row.sha256,
        selector=TextSelector(
            kind="text",
            char_start=span.char_start,
            char_end=span.char_end,
            locators=list(span.locators),
        ),
    )


class TextResolver:
    """The exact characters of a half-open span of a UTF-8 text artifact."""

    def resolve(self, target: AnchorTarget) -> TextEvidence:
        selector = _selected(target, TextSelector)
        text = decode_text(target.data, target.reference.artifact)
        return TextEvidence(kind="text", text=select_text(text, selector))


def decode_text(data: bytes, artifact: str) -> str:
    """Decode the exact UTF-8 text whose characters a selector counts."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise AnchorFailure("undecodable", f"{artifact} is not UTF-8") from error


def select_text(text: str, selector: TextSelector) -> str:
    """Open a text selector in an already decoded artifact."""
    if selector.char_end > len(text):
        raise AnchorFailure(
            "out-of-range", f"span ends at {selector.char_end}; the text has {len(text)}"
        )
    return text[selector.char_start : selector.char_end]


def convert_interval(start: int, end: int, source: Timebase, target: Timebase) -> tuple[int, int]:
    """The ``target`` ticks that cover ``[start, end)`` counted in ``source`` ticks."""
    scale = Fraction(source.numerator * target.denominator, source.denominator * target.numerator)
    return math.floor(start * scale), math.ceil(end * scale)


class MediaResolver:
    """The seek range of a selected interval, in the stream's own timebase."""

    def __init__(self, streams: StreamCatalog) -> None:
        self.streams = streams

    def resolve(self, target: AnchorTarget) -> MediaEvidence:
        selector = _selected(target, MediaSelector)
        stream = self.streams(target).get(selector.stream)
        if stream is None:
            raise AnchorFailure(
                "unknown-stream", f"{target.reference.artifact} has no stream {selector.stream}"
            )
        if stream.timebase is None:
            raise AnchorFailure("stream-without-timebase", f"{selector.stream} has no timebase")
        start, end = convert_interval(
            selector.start, selector.end, selector.timebase, stream.timebase
        )
        if end > stream.duration:
            raise AnchorFailure(
                "out-of-range",
                f"interval ends at tick {end}; {selector.stream} has {stream.duration}",
            )
        return MediaEvidence(
            kind="media", stream=selector.stream, timebase=stream.timebase, start=start, end=end
        )


class RecordResolver:
    """One record, or one field of it, by the record's stable producer key."""

    def __init__(self, records: RecordCatalog) -> None:
        self.records = records

    def resolve(self, target: AnchorTarget) -> RecordEvidence:
        selector = _selected(target, RecordSelector)
        record = self.records(target).get(selector.key)
        if record is None:
            raise AnchorFailure("unknown-record", f"no record has key {selector.key}")
        if selector.field is None:
            value: JsonValue = dict(record)
        elif selector.field in record:
            value = record[selector.field]
        else:
            raise AnchorFailure("unknown-field", f"record {selector.key} has no {selector.field}")
        return RecordEvidence(kind="record", key=selector.key, field=selector.field, value=value)


def _selected[S: TextSelector | MediaSelector | RecordSelector](
    target: AnchorTarget, kind: type[S]
) -> S:
    """The target's selector when this resolver serves its kind."""
    selector = target.reference.selector
    if not isinstance(selector, kind):
        raise AnchorFailure("unknown-selector", f"no {selector.kind} resolver is registered here")
    return selector


def json_records(key_field: str) -> RecordCatalog:
    """Read an artifact holding a JSON array of objects, keyed by each one's ``key_field``.

    An object without a non-empty string key has no stable identity and cannot be selected. Two
    objects with one key make the key ambiguous, so the artifact is refused.
    """

    def table(target: AnchorTarget) -> RecordTable:
        place = target.reference.artifact
        try:
            rows = json.loads(target.data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AnchorFailure("undecodable", f"{place} is not JSON") from error
        if not isinstance(rows, list):
            raise AnchorFailure("undecodable", f"{place} is not a JSON array of objects")
        return _keyed(place, rows, key_field)

    return table


def json_lines_records(key_field: str) -> RecordCatalog:
    """Read an artifact holding one JSON object per line, keyed as ``json_records`` keys them.

    Blank lines are skipped. A line that is not a JSON object makes the artifact undecodable.
    """

    def table(target: AnchorTarget) -> RecordTable:
        place = target.reference.artifact
        try:
            # JSON Lines separates records by LF only: a JSON string may hold U+2028 raw.
            lines = target.data.decode("utf-8").split("\n")
            rows = [json.loads(line) for line in lines if line.strip()]
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AnchorFailure("undecodable", f"{place} is not JSON Lines") from error
        return _keyed(place, rows, key_field)

    return table


def _keyed(place: str, rows: list[JsonValue], key_field: str) -> RecordTable:
    """Records by their non-empty string key; a record without one cannot be selected."""
    objects = [row for row in rows if isinstance(row, dict)]
    if len(objects) != len(rows):
        raise AnchorFailure("undecodable", f"{place} holds a record that is not an object")
    found: dict[str, Mapping[str, JsonValue]] = {}
    for row in objects:
        key = row.get(key_field)
        if not isinstance(key, str) or not key:
            continue
        if key in found:
            raise AnchorFailure("ambiguous-key", f"{place} holds two records keyed {key}")
        found[key] = row
    return found
