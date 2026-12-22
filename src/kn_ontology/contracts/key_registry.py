"""The v1 allocation ledger. Snapshots include retired definitions and producer ranges.

A snapshot declares the lowest schema version that holds its recipe types, so a new type never
changes the bytes or digest of a snapshot that does not use it.
"""

import hashlib
import json
from collections.abc import Iterator
from typing import Any, Final, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.key_recipe import (
    Collections,
    Kind,
    Member,
    Negative,
    Positive,
    Text,
    TimePolicy,
    Value,
)

__all__ = [
    "Allocation",
    "Kind",
    "Member",
    "Negative",
    "Positive",
    "Registry",
    "TimePolicy",
    "Value",
]

SCHEMA_ID = "kn-ontology.key-registry"
BASE_VERSION: Final = "1.0.0"
ARCHIVE_VERSION: Final = "1.1.0"
ARCHIVE_TYPE: Final = "archive"
TEST_START = 0x7F0
LIMIT = 0x800
TABLES = "f97563afab1a113dcf53aab1c60f471a7c40fd58bcc406d91119f6091307b869"


class Allocation(StrictRow):
    first: int
    last: int
    owner: Text


_FIXED = (
    Allocation(first=1, last=255, owner="kn-ontology"),
    Allocation(first=256, last=511, owner="book-ocr"),
    Allocation(first=512, last=1023, owner="kn-event-horizon"),
    Allocation(first=TEST_START, last=LIMIT - 1, owner="test"),
)


def _owners(ranges: tuple[Allocation, ...]) -> dict[int, str]:
    if not set(_FIXED) <= set(ranges) or tuple(sorted(ranges, key=lambda r: r.first)) != ranges:
        raise ValueError("registry.code_range: required ordered allocations")
    owners: dict[int, str] = {}
    for row in ranges:
        if not 0 < row.first <= row.last < LIMIT or (
            row not in _FIXED and row.owner in {r.owner for r in _FIXED}
        ):
            raise ValueError("registry.code_range")
        for code in range(row.first, row.last + 1):
            if code in owners:
                raise ValueError("registry.reuse: overlapping allocations")
            owners[code] = row.owner
    return owners


def _targets(value: Value) -> Iterator[str]:
    yield from value.accepts
    if value.item:
        yield from _targets(value.item)
    for m in value.members:
        yield from _targets(m.value)


def _types(value: Value) -> Iterator[str]:
    yield value.type
    if value.item:
        yield from _types(value.item)
    for m in value.members:
        yield from _types(m.value)


def _version(kinds: tuple[Kind, ...]) -> Literal["1.0.0", "1.1.0"]:
    """The lowest schema version that holds every recipe type in use."""
    used = {name for k in kinds for m in k.members for name in _types(m.value)}
    return ARCHIVE_VERSION if ARCHIVE_TYPE in used else BASE_VERSION


def narrow_schema(schema: dict[str, Any], version: str) -> None:
    """Restrict the registry's generated JSON Schema to one published schema version."""
    field = schema["properties"]["schema_version"]
    del field["enum"]
    field["const"] = version
    if version == BASE_VERSION:
        schema["$defs"]["Value"]["properties"]["type"]["enum"].remove(ARCHIVE_TYPE)
    else:
        # The model defaults to the base version, so a later one is always written out.
        del field["default"]
        schema["required"] = sorted((*schema["required"], "schema_version"))


def _terminates(value: Value, ready: set[str]) -> bool:
    if value.type in Collections:
        return not value.count or (value.item is not None and _terminates(value.item, ready))
    if value.type == "union":
        return any(_terminates(m.value, ready) for m in value.members)
    if value.accepts and not ready.intersection(value.accepts):
        return False
    return all(not m.required or _terminates(m.value, ready) for m in value.members)


def _dependencies(kinds: tuple[Kind, ...]) -> None:
    labels = {k.label for k in kinds}
    for k in kinds:
        refs = {label for m in k.members for label in _targets(m.value)}
        if not (refs | set(k.successors)) <= labels:
            raise ValueError("registry.unknown_kind")
        if k.label in k.successors or (k.successors and k.status == "active"):
            raise ValueError("invalid successor")
    _check_recursion(kinds, labels)


def _check_recursion(kinds: tuple[Kind, ...], labels: set[str]) -> None:
    ready: set[str] = set()
    while ready != labels:
        before = len(ready)
        ready.update(
            k.label
            for k in kinds
            if all(not m.required or _terminates(m.value, ready) for m in k.members)
        )
        if len(ready) == before:
            raise ValueError("reference.cycle: required recursion")


class Registry(ArtifactContract):
    schema_id: Literal["kn-ontology.key-registry"] = "kn-ontology.key-registry"
    schema_version: Literal["1.0.0", "1.1.0"] = BASE_VERSION
    domain: Literal["kn-key/v1"] = "kn-key/v1"
    unicode_version: Literal["15.0.0"] = "15.0.0"
    tables_sha256: str = TABLES
    normalizers: tuple[str, ...] = ("concept_label_v1", "nfc", "nfc_casefold", "nfkc_casefold")
    ranges: tuple[Allocation, ...] = _FIXED
    kinds: tuple[Kind, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate(self) -> Self:
        if (
            self.tables_sha256 != TABLES
            or self.normalizers != Registry.model_fields["normalizers"].default
        ):
            raise ValueError("registry.reuse: normalizer changed")
        owners = _owners(self.ranges)
        codes = [k.code for k in self.kinds]
        if len(set(codes)) != len(codes) or len({k.label for k in self.kinds}) != len(codes):
            raise ValueError("registry.reuse")
        if codes != sorted(codes) or any(owners.get(k.code) != k.owner for k in self.kinds):
            raise ValueError("registry.code_range")
        _dependencies(self.kinds)
        if self.schema_version != _version(self.kinds):
            raise ValueError("registry schema version does not match its recipe types")
        return self

    def canonical(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")

    @classmethod
    def read(cls, data: bytes, digest: str) -> Self:
        """Load exactly the bytes named by an independent snapshot pin."""
        registry = cls.model_validate_json(data)
        if data != registry.canonical() or digest != registry.digest:
            raise ValueError("unverified registry")
        return registry

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.canonical()).hexdigest()

    def extend(self, *kinds: Kind, allocations: tuple[Allocation, ...] = ()) -> Self:
        merged = tuple(sorted(self.kinds + kinds, key=lambda k: k.code))
        return type(self)(
            schema_version=_version(merged),
            ranges=tuple(sorted(self.ranges + allocations, key=lambda r: r.first)),
            kinds=merged,
        )

    def verify(self, producing: "Registry", digest: str) -> None:
        """Require the complete pinned manifest and all its historical allocations."""
        if producing.digest != digest:
            raise ValueError("unverified registry")
        if not set(producing.ranges) <= set(self.ranges):
            raise ValueError("registry.reuse: missing allocation")
        current = {k.code: k for k in self.kinds}
        for old in producing.kinds:
            new = current.get(old.code)
            if (
                new is None
                or new.definition() != old.definition()
                or (old.status == "retired" and new.status != "retired")
            ):
                raise ValueError("registry.reuse: incompatible snapshot")
