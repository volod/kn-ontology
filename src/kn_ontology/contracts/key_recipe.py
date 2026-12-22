"""Immutable, explicit type and field bindings for canonical key input."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import StrictRow

Name = Annotated[str, Field(pattern="^[a-z][a-z0-9_]*$")]
Label = Annotated[str, Field(pattern="^[a-z][a-z0-9]{0,11}$")]
Text = Annotated[str, Field(min_length=1)]
Normalizer = Literal["nfc", "nfc_casefold", "nfkc_casefold", "concept_label_v1"]
Precision = Literal["microsecond", "nanosecond"]
Collections = ("array", "set", "multiset")


class Member(StrictRow):
    name: Name
    field_id: Text
    value: "Value"
    required: bool = True


def check_members(members: tuple[Member, ...]) -> None:
    if len({m.name for m in members}) != len(members) or len({m.field_id for m in members}) != len(
        members
    ):
        raise ValueError("registry.reuse: duplicate member or field binding")


class Value(StrictRow):
    """members binds object fields, union tags, or the scope of a reference."""

    type: Literal[
        "string",
        "integer",
        "boolean",
        "large_integer",
        "decimal",
        "digest",
        "date",
        "partial_date",
        "microsecond",
        "nanosecond",
        "opaque",
        "archive",
        "object",
        "reference",
        "union",
        "array",
        "set",
        "multiset",
    ]
    normalizer: Normalizer | None = None
    choices: tuple[str, ...] = ()
    digits: int | None = Field(default=None, ge=1, le=65536)
    prefix: str = ""
    item: "Value|None" = None
    count: int | None = Field(default=None, gt=0)
    members: tuple[Member, ...] = ()
    accepts: tuple[Label, ...] = ()

    @model_validator(mode="after")
    def _validate(self) -> Self:
        check_members(self.members)
        allowed = {
            "string": {"normalizer", "choices"},
            "decimal": {"digits"},
            "opaque": {"prefix"},
            "archive": {"prefix"},
            "object": {"members"},
            "union": {"members"},
            "reference": {"members", "accepts"},
            **{name: {"item", "count"} for name in Collections},
        }
        options = set(self.model_dump(exclude_defaults=True)) - {"type"}
        if options - allowed.get(self.type, set()):
            raise ValueError("inapplicable recipe option")
        if self.type in Collections and not self.item:
            raise ValueError("missing collection type")
        if self.type == "reference" and not self.accepts:
            raise ValueError("missing target kinds")
        if self.type == "object" and not self.members:
            raise ValueError("missing members")
        if self.type == "union" and (
            len(self.members) < 2 or not all(m.required for m in self.members)
        ):
            raise ValueError("missing union alternatives")
        return self


Member.model_rebuild()


class Positive(StrictRow):
    raw: Text
    key: str = Field(pattern="^[a-z][a-z0-9]{0,11}-[0-9a-f]{32}$")


class Negative(StrictRow):
    raw: Text
    category: Text
    stage: Literal["Input", "Derivation", "Registry", "Codec", "Reference"]


class TimePolicy(StrictRow):
    member: Name
    source: Text
    precision: Precision
    peak_per_day: int = Field(gt=0)
    budget: Text
    append_heavy: Literal[True]
    immutable: Literal[True]


class Kind(StrictRow):
    code: int
    label: Label
    owner: Text
    meaning: Text
    members: tuple[Member, ...] = Field(min_length=1)
    layout: Literal["P", "T"] = "P"
    time: TimePolicy | None = None
    attributes: Literal["refused", "first-seen", "writer", "aggregate"] = "refused"
    authority: Text | None = None
    positive: tuple[Positive, ...] = Field(min_length=1)
    negative: tuple[Negative, ...] = Field(min_length=1)
    status: Literal["active", "retired"] = "active"
    successors: tuple[Label, ...] = ()

    @model_validator(mode="after")
    def _validate(self) -> Self:
        check_members(self.members)
        if (self.attributes in ("writer", "aggregate")) != (self.authority is not None):
            raise ValueError("declare the writer or aggregation rule")
        if (self.layout == "T") != (self.time is not None):
            raise ValueError("layout T requires its time policy")
        if self.time:
            fields = {m.name: m.value.type for m in self.members if m.required}
            if fields.get(self.time.member) != self.time.precision:
                raise ValueError(
                    "layout T requires an identifying instant of the declared precision"
                )
        if any(not v.key.startswith(self.label + "-") for v in self.positive):
            raise ValueError("vector label mismatch")
        return self

    def definition(self) -> dict[str, object]:
        return self.model_dump(exclude={"status", "successors"})
