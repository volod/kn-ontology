"""Typed literal checks, exact unit normalization, and interval overlap for statements."""

import math
from datetime import UTC
from fractions import Fraction

from kn_ontology.contracts.profiles import LiteralRange
from kn_ontology.contracts.statements import (
    DATE_LENGTH,
    LiteralValue,
    TimeInterval,
    instant,
)

# What a literal compares as: a datatype and an exact or textual value.
Comparable = tuple[str, Fraction | str | bool]


class ValueProblem(Exception):
    """Why a literal does not fit its range; ``code`` is the diagnostic code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def check_literal(found: LiteralValue, expected: LiteralRange) -> None:
    """Raise `ValueProblem` when the literal's JSON type, value, or unit does not fit."""
    datatype = expected.datatype
    if datatype != "quantity" and found.unit is not None:
        raise ValueProblem("unit", f"a {datatype} value has no unit, got {found.unit!r}")
    if not _fits(found.value, datatype):
        raise ValueProblem("datatype", f"expected a {datatype} value, got {found.value!r}")
    if expected.allowed and found.value not in expected.allowed:
        raise ValueProblem("value-not-allowed", f"{found.value!r} is not an allowed value")
    if datatype == "quantity" and found.unit not in {unit.symbol for unit in expected.units}:
        raise ValueProblem("unit", f"unit {found.unit!r} is not declared for this property")


def comparable(found: LiteralValue, expected: LiteralRange) -> Comparable:
    """The literal as it compares: a quantity in the base unit, a number or time exactly."""
    value = found.value
    datatype = expected.datatype
    if datatype == "quantity":
        unit = next(row for row in expected.units if row.symbol == found.unit)
        return datatype, _exact(value) * Fraction(unit.numerator, unit.denominator)
    if datatype in {"integer", "decimal"}:
        return datatype, _exact(value)
    if datatype in {"date", "datetime"} and isinstance(value, str):
        return datatype, instant(value).astimezone(UTC).isoformat()
    if isinstance(value, str | bool):
        return datatype, value
    raise ValueError(f"{value!r} is not a checked {datatype} value")


def overlaps(first: TimeInterval | None, second: TimeInterval | None) -> bool:
    """Whether two half-open intervals share an instant; a missing interval is unbounded."""
    if first is None or second is None:
        return True
    return _before(first.start, second.end) and _before(second.start, first.end)


def _before(start: str | None, end: str | None) -> bool:
    return start is None or end is None or instant(start) < instant(end)


def _fits(value: str | bool | int | float, datatype: str) -> bool:
    if datatype == "string":
        return isinstance(value, str)
    if datatype == "boolean":
        return isinstance(value, bool)
    if datatype == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if datatype in {"decimal", "quantity"}:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return False
        return math.isfinite(value)
    if not isinstance(value, str):
        return False
    return _is_time(value, date_only=datatype == "date")


def _is_time(text: str, *, date_only: bool) -> bool:
    if date_only != (len(text) == DATE_LENGTH):
        return False
    try:
        instant(text)
    except ValueError:
        return False
    return True


def _exact(value: str | bool | int | float) -> Fraction:
    """A number exactly as written: a float through its shortest decimal form."""
    if isinstance(value, float):
        return Fraction(repr(value))
    if isinstance(value, int) and not isinstance(value, bool):
        return Fraction(value)
    raise ValueError(f"not a number: {value!r}")
