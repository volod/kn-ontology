"""Literals must match their datatype exactly; quantities compare in the base unit."""

import pytest

from kn_ontology.contracts.profiles import LiteralRange, Unit
from kn_ontology.contracts.statements import LiteralValue
from kn_ontology.profiles.values import ValueProblem, check_literal, comparable

HOURS = LiteralRange(
    kind="literal",
    datatype="quantity",
    units=[Unit(symbol="h"), Unit(symbol="min", denominator=60)],
)


def _range(datatype: str) -> LiteralRange:
    return LiteralRange.model_validate({"kind": "literal", "datatype": datatype})


@pytest.mark.parametrize(
    ("datatype", "good", "bad"),
    [
        ("string", "x", 1),
        ("integer", 3, True),
        ("integer", 3, 3.5),
        ("decimal", 0.1, float("nan")),
        ("decimal", 2, "2"),
        ("boolean", False, 0),
        ("date", "2026-04-01", "2026-04-01T00:00:00Z"),
        ("datetime", "2026-04-01T08:00:00+02:00", "2026-04-01T08:00:00"),
        ("datetime", "2026-04-01T08:00:00Z", "2026-04-01"),
        ("date", "2026-04-01", "2026-13-01"),
    ],
)
def test_each_datatype_admits_only_its_json_type(datatype: str, good: object, bad: object) -> None:
    check_literal(LiteralValue(kind="literal", value=good), _range(datatype))  # type: ignore[arg-type]
    with pytest.raises(ValueProblem) as raised:
        check_literal(LiteralValue(kind="literal", value=bad), _range(datatype))  # type: ignore[arg-type]
    assert raised.value.code == "datatype"


def test_units_belong_to_quantities_and_compare_exactly() -> None:
    with pytest.raises(ValueProblem) as raised:
        check_literal(LiteralValue(kind="literal", value="x", unit="h"), _range("string"))
    assert raised.value.code == "unit"
    with pytest.raises(ValueProblem) as missing:
        check_literal(LiteralValue(kind="literal", value=2), HOURS)
    assert missing.value.code == "unit"
    half = comparable(LiteralValue(kind="literal", value=2.5, unit="h"), HOURS)
    minutes = comparable(LiteralValue(kind="literal", value=150, unit="min"), HOURS)
    tenth = comparable(LiteralValue(kind="literal", value=0.1, unit="h"), HOURS)
    six = comparable(LiteralValue(kind="literal", value=6, unit="min"), HOURS)
    assert half == minutes and tenth == six


def test_times_compare_as_instants() -> None:
    first = comparable(
        LiteralValue(kind="literal", value="2026-04-01T10:00:00+02:00"), _range("datetime")
    )
    second = comparable(
        LiteralValue(kind="literal", value="2026-04-01T08:00:00Z"), _range("datetime")
    )
    assert first == second
