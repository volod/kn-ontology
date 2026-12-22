"""Small constructors for registering kn-ontology recipes and their conformance vectors."""

import json
from typing import Literal

from kn_ontology.contracts.key_registry import Kind, Member, Negative, Positive, Value

STRING = Value(type="string")
DIGEST = Value(type="digest")
INTEGER = Value(type="integer")
BOOLEAN = Value(type="boolean")
DECIMAL = Value(type="decimal")
LARGE_INTEGER = Value(type="large_integer")
# An ISO date or an instant with an explicit offset, kept apart by the union's discriminator.
WHEN = Value(
    type="union",
    members=(
        Member(name="date", field_id="time.date", value=Value(type="date")),
        Member(name="instant", field_id="time.instant", value=Value(type="nanosecond")),
    ),
)


def field(name: str, field_id: str, value: Value = STRING, *, required: bool = True) -> Member:
    return Member(name=name, field_id=field_id, value=value, required=required)


def ref(*labels: str) -> Value:
    return Value(type="reference", accepts=labels)


def choices(*names: str) -> Value:
    return Value(type="string", choices=names)


def obj(*members: Member) -> Value:
    return Value(type="object", members=members)


def union(*members: Member) -> Value:
    return Value(type="union", members=members)


def collection(
    kind: Literal["array", "set", "multiset"], item: Value, count: int | None = None
) -> Value:
    return Value(type=kind, item=item, count=count)


def kind(
    code: int,
    label: str,
    meaning: str,
    members: tuple[Member, ...],
    example: dict[str, object],
    key: str,
) -> Kind:
    """A kn-ontology kind whose negative vector omits its first required member."""
    first = next(row.name for row in members if row.required)
    missing = {name: value for name, value in example.items() if name != first}
    return Kind(
        code=code,
        label=label,
        owner="kn-ontology",
        meaning=meaning,
        members=members,
        positive=(Positive(raw=_json(example), key=key),),
        negative=(Negative(raw=_json(missing), category="absence.required", stage="Input"),),
    )


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
