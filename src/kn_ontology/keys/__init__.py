"""Content keys and verified references under a pinned allocation manifest."""

import hashlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from kn_ontology.contracts.key_registry import Kind, Registry, Value

from ._canonical import Canonical, _normalize, encode
from ._codec import KeyErrorDetail, _pack, check_day
from ._core import CORE
from ._digests import DIGEST_PATTERN, name_digest, text_digest, version_digest
from ._digests import key_pattern as _key_pattern
from ._scalars import digest_text, instant

__all__ = [
    "CORE",
    "DIGEST_PATTERN",
    "KEYS",
    "Identity",
    "KeyErrorDetail",
    "KeySpace",
    "Ledger",
    "Record",
    "admit",
    "check_key",
    "identify",
    "issue",
    "key_pattern",
    "name_digest",
    "text_digest",
    "version_digest",
]


@dataclass(frozen=True)
class Identity:
    canonical: bytes
    digest: str
    hash_hex: str
    day: int | None
    text: str


@dataclass(frozen=True)
class Record:
    """One proposal with fields or trusted retained identity material."""

    key: str
    fields: Mapping[str, object] | None = None
    digest: str | None = None
    day: int | None = None
    attributes: bytes = b""
    writer: str | None = None


class KeySpace(Canonical):
    def __init__(
        self,
        registry: Registry = CORE,
        *,
        history: Iterable[Registry] = (),
        test_mode: bool = False,
    ) -> None:
        # Revalidate even instances built with model_copy or model_construct.
        registry = Registry.model_validate_json(registry.model_dump_json())
        for old in (CORE, *history):
            registry.verify(old, old.digest)
        super().__init__(registry, test_mode)
        for kind in registry.kinds:
            self._verify_vectors(kind)

    def _vector(self, label: str, raw: str) -> Identity:
        data = self.canonical(label, self.parse_input(raw))
        return self._identity(label, data, None)

    def _verify_vectors(self, kind: Kind) -> None:
        for positive in kind.positive:
            try:
                result = self._vector(kind.label, positive.raw)
            except ValueError as exc:
                raise ValueError("invalid positive vector") from exc
            if result.text != positive.key:
                raise ValueError("positive vector mismatch")
        for negative in kind.negative:
            try:
                self._vector(kind.label, negative.raw)
            except KeyErrorDetail as exc:
                if (exc.category, exc.stage) == (negative.category, negative.stage):
                    continue
            raise ValueError("negative vector mismatch")

    def derive(self, label: str, fields: object, *, day: int | None = None) -> Identity:
        self._lookup(label, issue=True)
        return self._identity(label, self.canonical(label, fields), day)

    def from_canonical(self, label: str, data: bytes, *, day: int | None = None) -> Identity:
        result = self.derive(label, self.parse_input(data), day=day)
        if result.canonical != data:
            raise KeyErrorDetail("shape.noncanonical")
        return result

    def _identity(self, label: str, data: bytes, day: int | None) -> Identity:
        kind = self._lookup(label)
        time = str(self.parse_input(data)[kind.time.member]) if kind.time else None
        day = check_day(kind, day, time)
        digest = hashlib.sha256(data).hexdigest()
        hashed, binary = _pack(kind.code, digest, day)
        return Identity(data, digest, hashed, day, self.to_text(binary))

    def from_digest(
        self, label: str, digest: str, *, day: int | None = None, time: str | None = None
    ) -> str:
        """Use only a verified SHA-256 of this recipe's canonical input."""
        kind = self._lookup(label, issue=True)
        if time is not None and kind.time:
            time = instant(time, kind.time.precision)
        day = check_day(kind, day, time)
        return self.to_text(_pack(kind.code, digest_text(digest), day)[1])

    def reference(
        self,
        rule: Value,
        value: object,
        *,
        scope: dict[str, object] | None = None,
        fields: dict[str, object] | None = None,
    ) -> str:
        """Validate shape and target, optionally checking expected scope and identifying fields."""
        if rule.type != "reference":
            raise KeyErrorDetail("reference.kind")
        if isinstance(value, bytes):
            value = self.to_text(value)
        verified = _normalize(rule, self._validate(rule, value, 1))
        key = verified["key"] if isinstance(verified, dict) else verified
        assert isinstance(key, str)
        if scope is not None:
            expected = self._validate(rule, {"key": key, "scope": scope}, 1)
            if encode(verified) != encode(_normalize(rule, expected)):
                raise KeyErrorDetail("reference.scope")
        if fields is not None:
            binary = self.to_bytes(key)
            day = (int.from_bytes(binary[:4]) >> 4) & 65535 if self.kind(key).time else None
            self._material(Record(key, fields, day=day))
        return key

    def check_dependencies(self, graph: Mapping[str, Iterable[str]]) -> None:
        """Check a complete set of already typed instance dependencies, including roots."""
        sorter: TopologicalSorter[str] = TopologicalSorter()
        for key, targets in graph.items():
            self.kind(key)
            deps = tuple(targets)
            if any(target not in graph for target in deps):
                raise KeyErrorDetail("reference.missing")
            sorter.add(key, *deps)
        try:
            sorter.prepare()
        except CycleError as exc:
            raise KeyErrorDetail("reference.cycle") from exc

    def _material(self, row: Record) -> tuple[str, bytes | None]:
        kind = self.kind(row.key)
        if row.fields is not None:
            data = self.canonical(kind.label, dict(row.fields))
            found = self._identity(kind.label, data, row.day)
            if found.text != row.key or (row.digest is not None and row.digest != found.digest):
                raise KeyErrorDetail("identity.mismatch")
            return found.digest, data
        if row.digest is None:
            raise KeyErrorDetail("identity.unverifiable")
        day = check_day(kind, row.day)
        if _pack(kind.code, digest_text(row.digest), day)[1] != self.to_bytes(row.key):
            raise KeyErrorDetail("identity.mismatch")
        return row.digest, None

    def reconcile(
        self,
        rows: Iterable[Record],
        *,
        aggregators: Mapping[str, Callable[[bytes, bytes], bytes]] | None = None,
    ) -> dict[str, bytes]:
        """Stage a batch in encounter order, returning attributes only on full success."""
        material: dict[str, tuple[str, bytes | None]] = {}
        result: dict[str, bytes] = {}
        for row in rows:
            key = row.key
            kind = self.kind(key)
            digest, data = self._material(row)
            prior, canonical = material.get(key, (digest, None))
            if prior != digest or (
                canonical is not None and data is not None and data != canonical
            ):
                raise KeyErrorDetail("identity.conflict")
            material[key] = (digest, canonical or data)
            result[key] = _attributes(kind, row, result.get(key), aggregators)
        return result


def _attributes(
    kind: Kind,
    row: Record,
    prior: bytes | None,
    aggregators: Mapping[str, Callable[[bytes, bytes], bytes]] | None,
) -> bytes:
    if kind.attributes == "writer":
        if row.writer != kind.authority:
            raise KeyErrorDetail("attributes.writer")
        return row.attributes
    if prior is None or prior == row.attributes:
        return row.attributes
    if kind.attributes == "first-seen":
        return prior
    if kind.attributes == "refused":
        raise KeyErrorDetail("attributes.conflict")
    combine = (aggregators or {}).get(kind.authority or "")
    if not combine:
        raise KeyErrorDetail("attributes.aggregate")
    return combine(prior, row.attributes)


KEYS = KeySpace()


def identify(label: str, fields: Mapping[str, object]) -> Identity:
    """The canonical identity and key of a production kind from its projected fields."""
    return KEYS.derive(label, dict(fields))


def issue(label: str, fields: Mapping[str, object]) -> str:
    """The text key of a production kind from its explicitly projected identifying fields."""
    return identify(label, fields).text


class Ledger:
    """A dictionary or deduplication boundary: a repeated key must repeat its identity.

    ``admit`` reports whether the key is new. Equal keys with other canonical bytes are a key
    conflict, never a merge or an overwrite.
    """

    def __init__(self) -> None:
        self._seen: dict[str, bytes] = {}

    def admit(self, found: Identity) -> bool:
        known = self._seen.get(found.text)
        if known is None:
            self._seen[found.text] = found.canonical
            return True
        if known != found.canonical:
            raise KeyErrorDetail("identity.conflict")
        return False


def check_key(label: str, key: str, fields: Mapping[str, object]) -> None:
    """Refuse a record whose key differs from a fresh derivation of its identifying fields."""
    if issue(label, fields) != key:
        raise KeyErrorDetail("identity.mismatch")


def admit[T](index: dict[str, T], key: str, row: T) -> bool:
    """Add a keyed row to a dictionary boundary, reporting whether the key is new.

    A repeated key must repeat an equal row: anything else is a key conflict, never a merge or an
    overwrite.
    """
    known = index.setdefault(key, row)
    if known != row:
        raise KeyErrorDetail("identity.conflict")
    return known is row


def key_pattern(*labels: str, registry: Registry = CORE) -> str:
    """The schema pattern of a field that accepts keys of exactly these kinds.

    A producer passes its merged registry to name its own kinds, alone or with core kinds.
    """
    return _key_pattern(registry, *labels)
