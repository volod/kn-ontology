"""Lossless scalar validation, with no implicit local time or decimal context."""

import hashlib
import json
import re
from bisect import bisect_right
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unicodedata import normalize

from kn_ontology.contracts.key_registry import TABLES, Value

from ._codec import KeyErrorDetail

_TABLE = Path(__file__).with_name("unicode15.json").read_bytes()
if hashlib.sha256(_TABLE).hexdigest() != TABLES:
    raise RuntimeError("key Unicode tables failed verification")
_CHANGES, _SPACE, _FOLD, _COMPAT = json.loads(_TABLE)
_PUNCT = str.maketrans("\u2010\u2011\u2012\u2013\u2018\u2019\u201c\u201d", "----''\"\"")
_WHITESPACE = re.compile("[" + re.escape(_SPACE) + "]+")
_INSTANT = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:([0-9]{2}))(?:\.([0-9]+))?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?"
)
_DIGEST = r"[0-9a-f]{64}"
# The UUID version each UUID-valued recipe type admits, in the RFC variant and lowercase.
_UUID_VERSIONS = {"opaque": 7, "archive": 5}
MAX_BYTES = 65536


def string(value: object, normalized: bool = False) -> str:
    if not isinstance(value, str):
        raise KeyErrorDetail("type.union")
    if "\0" in value:
        raise KeyErrorDetail("string.nul")
    if re.search("[\ud800-\udfff]", value):
        raise KeyErrorDetail("string.surrogate")
    if normalized and any(bisect_right(_CHANGES, ord(c)) % 2 == 0 for c in value):
        raise KeyErrorDetail("string.unassigned")
    return value


def normalized(text: str, rule: Value) -> str:
    # NFC is stable across UCD upgrades for inputs assigned in the pinned repertoire.
    if rule.normalizer == "nfkc_casefold":
        text = normalize("NFC", "".join(_COMPAT.get(c, c) for c in text))
    elif rule.normalizer:
        text = normalize("NFC", text)
        if rule.normalizer == "concept_label_v1":
            text = text.translate(_PUNCT)
            text = _WHITESPACE.sub(" ", "".join(_FOLD.get(c, c) for c in text)).strip(" ,.;:")
            if not text:
                raise KeyErrorDetail("absence.required")
        elif rule.normalizer == "nfc_casefold":
            text = normalize("NFC", "".join(_FOLD.get(c, c) for c in text))
    if rule.choices and text not in rule.choices:
        raise KeyErrorDetail("type.union")
    return text


def decimal_text(value: object, limit: int) -> str:
    if isinstance(value, str):
        if value == "-0" or not re.fullmatch(r"-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?", value):
            raise KeyErrorDetail("decimal.form")
        if len(value.removeprefix("-").replace(".", "")) > limit:
            raise KeyErrorDetail("decimal.limits")
        return value
    if not isinstance(value, Decimal) or not value.is_finite():
        raise KeyErrorDetail("decimal.form")
    if not value:
        return "0"
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    point = len(digits) + exponent
    significant = "".join(map(str, digits)).rstrip("0")
    if max(1, point) + max(0, len(significant) - point) > limit:
        raise KeyErrorDetail("decimal.limits")
    whole = significant[: max(0, point)].ljust(max(1, point), "0")
    fraction = "0" * (-point) + significant[max(0, point) :]
    return ("-" if sign else "") + whole + ("." + fraction if fraction else "")


def instant(text: str, precision: str) -> str:
    match = _INSTANT.fullmatch(text)
    if not match:
        raise KeyErrorDetail("instant.calendar")
    clock, seconds, fraction, zone = match.groups("")
    width = 6 if precision == "microsecond" else 9
    if not zone:
        raise KeyErrorDetail("instant.zone")
    if seconds == "60":
        raise KeyErrorDetail("instant.leap_second")
    if len(fraction) > width:
        raise KeyErrorDetail("instant.precision")
    try:
        utc = datetime.fromisoformat(clock + zone).astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise KeyErrorDetail("instant.calendar") from exc
    return utc.isoformat()[:19] + "." + fraction.ljust(width, "0") + "Z"


def digest_text(value: object) -> str:
    text = string(value)
    if not re.fullmatch(_DIGEST, text):
        raise KeyErrorDetail("type.union")
    return text


def _text(rule: Value, text: str) -> str:
    if rule.type == "large_integer" and not re.fullmatch("0|-?[1-9][0-9]*", text):
        raise KeyErrorDetail("decimal.form")
    version = _UUID_VERSIONS.get(rule.type)
    if version and not re.fullmatch(
        re.escape(rule.prefix)
        + rf"[a-f0-9]{{8}}-[a-f0-9]{{4}}-{version}[a-f0-9]{{3}}-[89ab][a-f0-9]{{3}}-[a-f0-9]{{12}}",
        text,
    ):
        raise KeyErrorDetail("type.union")
    if rule.type == "date":
        try:
            if date.fromisoformat(text).isoformat() != text:
                raise ValueError
        except ValueError as exc:
            raise KeyErrorDetail("instant.calendar") from exc
    if rule.type in ("microsecond", "nanosecond"):
        return instant(text, rule.type)
    if rule.type == "digest":
        return digest_text(text)
    return text


def _partial_date(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or value.keys() != {"precision", "value"}:
        raise KeyErrorDetail("type.union")
    precision = string(value["precision"])
    text = string(value["value"])
    suffix = {"year": "-01-01", "month": "-01"}.get(precision)
    if not suffix or len(text) + len(suffix) != 10:
        raise KeyErrorDetail("instant.calendar")
    _text(Value(type="date"), text + suffix)
    return {"precision": precision, "value": text}


def scalar(rule: Value, value: object) -> object:
    if rule.type == "partial_date":
        return _partial_date(value)
    if rule.type in ("integer", "boolean"):
        if type(value) is not (int if rule.type == "integer" else bool):
            raise KeyErrorDetail("type.boolean_integer")
        if isinstance(value, int) and abs(value) >= 2**53:
            raise KeyErrorDetail("type.integer_range")
        return value
    if rule.type == "decimal":
        return decimal_text(value, rule.digits or MAX_BYTES)
    return _text(rule, string(value, rule.normalizer is not None))
