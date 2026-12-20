"""Producer objects and qualified statements under a domain profile.

A **producer object** has its own namespaced identity, a profile type, and a display label; its
label never decides identity. It can carry evidence of its mentions and mappings to pinned
reference concepts. A **statement** links a subject object to an object or a literal value under
one profile, with qualifiers, evidence references, and producer provenance. Three times keep their
separate meanings: ``effective`` is when the statement holds, ``event_time`` is when the source
event happened, and ``recorded_at`` is when the producer recorded it. A statement's ID is the
`st` key of everything else it says, so other evidence or provenance makes another statement.
A float literal enters the key as the exact decimal of its shortest round-trip text.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.anchors import EvidenceReference, reference_id
from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.profiles import NAME_PATTERN, ProfileRef
from kn_ontology.contracts.snapshot import LOGICAL_ID_PATTERN
from kn_ontology.contracts.taxonomy import MappingKind, MappingState
from kn_ontology.keys import admit, issue, key_pattern

STATEMENT_ID_PATTERN = key_pattern("st")
DATE_LENGTH = len("2000-01-01")


def instant(text: str) -> datetime:
    """An ISO 8601 date (midnight UTC) or a datetime with an explicit offset, as an instant."""
    if len(text) == DATE_LENGTH:
        day = date.fromisoformat(text)
        return datetime(day.year, day.month, day.day, tzinfo=UTC)
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        raise ValueError(f"datetime {text} has no UTC offset")
    return moment


class TimeInterval(StrictRow):
    """A half-open interval of dates or offset datetimes; a missing bound is unbounded."""

    start: str | None = None
    end: str | None = None

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        if self.start is None and self.end is None:
            raise ValueError("a time interval needs at least one bound")
        if self.start is not None and self.end is not None:
            if instant(self.end) <= instant(self.start):
                raise ValueError("a time interval must end after it starts")
        else:
            instant(self.start or self.end or "")
        return self


class ObjectMapping(StrictRow):
    """A mapping of a producer object to a concept of a pinned scheme, with its review state."""

    scheme_id: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)
    kind: MappingKind
    state: MappingState


class ProducerObject(StrictRow):
    """An object with the producer's own identity; equal labels never make equal objects."""

    object_id: str = Field(pattern=LOGICAL_ID_PATTERN)
    type: str = Field(pattern=NAME_PATTERN)
    label: str = Field(min_length=1)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    mappings: list[ObjectMapping] = Field(default_factory=list)


class ObjectValue(StrictRow):
    kind: Literal["object"]
    object_id: str = Field(pattern=LOGICAL_ID_PATTERN)


class LiteralValue(StrictRow):
    """A literal; the profile's datatype decides which JSON type and unit it may have."""

    kind: Literal["literal"]
    value: str | bool | int | float
    unit: str | None = Field(default=None, min_length=1)


Value = Annotated[ObjectValue | LiteralValue, Field(discriminator="kind")]


class Qualifier(StrictRow):
    name: str = Field(pattern=NAME_PATTERN)
    value: str = Field(min_length=1)


class Provenance(StrictRow):
    """Who produced the statement and how: a producer namespace, a method, an optional agent."""

    producer: str = Field(pattern=NAME_PATTERN)
    method: str = Field(min_length=1)
    agent: str | None = Field(default=None, min_length=1)


class StatementBody(StrictRow):
    """Everything a statement says; its ID derives from these fields."""

    profile: ProfileRef
    subject: str = Field(pattern=LOGICAL_ID_PATTERN)
    property: str = Field(pattern=NAME_PATTERN)
    value: Value
    qualifiers: list[Qualifier] = Field(default_factory=list)
    effective: TimeInterval | None = None
    event_time: TimeInterval | None = None
    recorded_at: str | None = None
    evidence: list[EvidenceReference] = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def _check_rows(self) -> Self:
        names = [row.name for row in self.qualifiers]
        if names != sorted(set(names)):
            raise ValueError("statement qualifiers must have unique names in sorted order")
        keys = [reference_id(row) for row in self.evidence]
        if keys != sorted(set(keys)):
            raise ValueError("statement evidence must be distinct and sorted by reference ID")
        if self.recorded_at is not None:
            instant(self.recorded_at)
        return self

    def qualifier(self, name: str) -> str | None:
        return next((row.value for row in self.qualifiers if row.name == name), None)


class Statement(StatementBody):
    statement_id: str = Field(pattern=STATEMENT_ID_PATTERN)

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        if self.statement_id != statement_id(self):
            raise ValueError("statement ID does not match its content")
        return self


def statement_id(body: StatementBody) -> str:
    """Recipe `st`: everything the statement says, with typed values, times and evidence."""
    value = body.value
    projected = (
        {"type": "object", "value": value.object_id}
        if isinstance(value, ObjectValue)
        else {"type": "literal", "value": {"value": _literal(value.value), "unit": value.unit}}
    )
    return issue(
        "st",
        {
            "profile": body.profile.model_dump(mode="json"),
            "subject": body.subject,
            "property": body.property,
            "value": projected,
            "qualifiers": [row.model_dump(mode="json") for row in body.qualifiers],
            "effective": _interval(body.effective),
            "event_time": _interval(body.event_time),
            "recorded_at": when(body.recorded_at),
            "evidence": [reference_id(row) for row in body.evidence],
            "provenance": body.provenance.model_dump(mode="json"),
        },
    )


def when(text: str | None) -> dict[str, str] | None:
    """A date or an offset datetime as the key recipe's discriminated time."""
    if text is None:
        return None
    return {"type": "date" if len(text) == DATE_LENGTH else "instant", "value": text}


def _interval(row: TimeInterval | None) -> dict[str, object] | None:
    return None if row is None else {"start": when(row.start), "end": when(row.end)}


def _literal(value: str | bool | int | float) -> dict[str, object]:
    if isinstance(value, bool):
        return {"type": "boolean", "value": value}
    if isinstance(value, int):
        return {"type": "integer", "value": value}
    if isinstance(value, float):
        return {"type": "decimal", "value": Decimal(repr(value))}
    return {"type": "string", "value": value}


def make_statement(body: StatementBody) -> Statement:
    """The statement with its derived ID."""
    return Statement(**dict(body), statement_id=statement_id(body))


def sorted_evidence(references: list[EvidenceReference]) -> list[EvidenceReference]:
    """Distinct references in the order a statement keeps them."""
    unique: dict[str, EvidenceReference] = {}
    for row in references:
        admit(unique, reference_id(row), row)
    return [unique[key] for key in sorted(unique)]
