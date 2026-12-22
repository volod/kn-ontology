"""Validate the whole projection before normalization, sorting or deduplication."""

import json
import re

from kn_ontology.contracts.key_recipe import Collections, Member, Value

from ._codec import Codec, KeyErrorDetail
from ._scalars import MAX_BYTES, normalized, scalar, string

MAX_DEPTH = 16


def encode(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def _integer(raw: str) -> int:
    # Reject values too wide for the interoperable range before Python's conversion limit.
    if len(raw.lstrip("-")) > 16:
        raise KeyErrorDetail("type.integer_range")
    return int(raw)


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(rows)
    if len(result) != len(rows):
        raise KeyErrorDetail("shape.duplicate")
    return result


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise KeyErrorDetail("type.union")
    for name in value:
        if not isinstance(name, str) or not re.fullmatch("[a-z][a-z0-9_]*", name):
            raise KeyErrorDetail("shape.member_name")
    return value


def _union(rule: Value, value: object) -> Member:
    row = _object(value)
    if row.keys() == {"type", "value"}:
        for alternative in rule.members:
            if alternative.name == row["type"]:
                return alternative
    raise KeyErrorDetail("type.union")


def _check_node(value: object, depth: int) -> None:
    if isinstance(value, float):
        raise KeyErrorDetail("type.float")
    if depth > MAX_DEPTH and isinstance(value, dict | list):
        raise KeyErrorDetail("shape.depth")
    if value is None:
        raise KeyErrorDetail("absence.required")


class Canonical(Codec):
    @staticmethod
    def parse_input(raw: str | bytes) -> dict[str, object]:
        try:
            return _object(json.loads(raw, object_pairs_hook=_pairs, parse_int=_integer))
        except RecursionError as exc:
            raise KeyErrorDetail("shape.depth") from exc
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise KeyErrorDetail("type.union") from exc

    def _members(self, members: tuple[Member, ...], value: object, depth: int) -> dict[str, object]:
        _check_node(value, depth)
        row = _object(value)
        if row.keys() - {m.name for m in members}:
            raise KeyErrorDetail("shape.undeclared")
        return {
            m.name: self._validate(m.value, row.get(m.name), depth + 1)
            for m in members
            if m.required or row.get(m.name) is not None
        }

    def _reference(self, rule: Value, value: object, depth: int) -> object:
        if rule.members:
            if not isinstance(value, dict) or value.keys() != {"key", "scope"}:
                raise KeyErrorDetail("reference.scope")
            try:
                scope = self._members(rule.members, value["scope"], depth + 1)
            except KeyErrorDetail as exc:
                if exc.category in ("shape.undeclared", "absence.required", "type.union"):
                    raise KeyErrorDetail("reference.scope") from exc
                raise
            key = string(value["key"])
            result: object = {"scope": scope, "key": key}
        else:
            if isinstance(value, dict):
                raise KeyErrorDetail("reference.scope")
            key = string(value)
            result = key
        if self.kind(key).label not in rule.accepts:
            raise KeyErrorDetail("reference.kind")
        return result

    def _validate(self, rule: Value, value: object, depth: int) -> object:
        _check_node(value, depth)
        if rule.type == "reference":
            return self._reference(rule, value, depth)
        if rule.type == "object":
            return self._members(rule.members, value, depth)
        if rule.type == "union":
            alt = _union(rule, value)
            return {
                "type": alt.name,
                "value": self._validate(alt.value, _object(value)["value"], depth + 1),
            }
        if rule.type in Collections:
            if not isinstance(value, list) or rule.item is None:
                raise KeyErrorDetail("type.union")
            if any(item is None for item in value):
                raise KeyErrorDetail("absence.null_element")
            return [self._validate(rule.item, x, depth + 1) for x in value]
        return scalar(rule, value)

    def canonical(self, label: str, fields: object) -> bytes:
        members = self._lookup(label).members
        valid = self._members(members, fields, 1)
        result = encode(_project(members, valid))
        if len(result) > MAX_BYTES:
            raise KeyErrorDetail("shape.size")
        return result


def _project(members: tuple[Member, ...], valid: dict[str, object]) -> dict[str, object]:
    return {m.name: _normalize(m.value, valid[m.name]) for m in members if m.name in valid}


def _normalize(rule: Value, value: object) -> object:
    if rule.item:
        assert isinstance(value, list)
        return _collection(rule, [_normalize(rule.item, x) for x in value])
    if rule.type == "object":
        return _project(rule.members, _object(value))
    if rule.type == "union":
        alt = _union(rule, value)
        assert isinstance(value, dict)
        return {"type": alt.name, "value": _normalize(alt.value, value["value"])}
    if rule.type == "reference" and rule.members:
        assert isinstance(value, dict)
        return {"key": value["key"], "scope": _project(rule.members, value["scope"])}
    if rule.type == "string":
        assert isinstance(value, str)
        return normalized(value, rule)
    return value


def _collection(rule: Value, items: list[object]) -> list[object]:
    if rule.type == "set":
        distinct = {encode(x): x for x in items}
        items = [distinct[k] for k in sorted(distinct)]
    elif rule.type == "multiset":
        items.sort(key=encode)
    if rule.count and len(items) != rule.count:
        raise KeyErrorDetail("type.union")
    return items
