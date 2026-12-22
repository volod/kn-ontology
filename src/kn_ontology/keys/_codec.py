"""Exact UUIDv8 layout and the two wire forms."""

import hashlib
import re
from datetime import date

from kn_ontology.contracts.key_registry import LIMIT, TEST_START, Kind, Registry


class KeyErrorDetail(ValueError):
    def __init__(self, category: str) -> None:
        self.category = category
        self.stage = {
            "codec": "Codec",
            "registry": "Registry",
            "layout": "Derivation",
            "reference": "Reference",
        }.get(category.partition(".")[0], "Input")
        super().__init__(category)


def _pack(code: int, digest: str, day: int | None) -> tuple[str, bytes]:
    h = hashlib.sha256(b"kn-key/v1\0" + code.to_bytes(2) + bytes.fromhex(digest))
    bits = int.from_bytes(h.digest()) >> (256 - (110 if day is None else 94))
    if day is not None:
        bits |= day << 94
    top = bits >> 74
    mid = (bits >> 62) & 0xFFF
    low = bits & ((1 << 62) - 1)
    key = (code << 116) | (top << 80) | (8 << 76) | (mid << 64) | (2 << 62) | low
    return h.hexdigest(), key.to_bytes(16)


def check_day(kind: Kind, day: int | None, instant: str | None = None) -> int | None:
    if kind.layout == "P":
        if day is not None or instant is not None:
            raise KeyErrorDetail("layout.day_mismatch")
        return None
    if instant is not None:
        actual = (date.fromisoformat(instant[:10]) - date(1970, 1, 1)).days
        if day is not None and (type(day) is not int or day != actual):
            raise KeyErrorDetail("layout.day_mismatch")
        day = actual
    if day is None:
        raise KeyErrorDetail("layout.day_missing")
    if type(day) is not int or not 0 <= day <= 65535:
        raise KeyErrorDetail("layout.day_range")
    return day


class Codec:
    def __init__(self, registry: Registry, test_mode: bool = False) -> None:
        self._by_label = {k.label: k for k in registry.kinds}
        self._by_code = {k.code: k for k in registry.kinds}
        self._test = test_mode
        if not test_mode and max(self._by_code) >= TEST_START:
            raise KeyErrorDetail("registry.test_kind")
        self._registry = registry

    @property
    def registry(self) -> Registry:
        return self._registry

    def _lookup(self, label: str, *, issue: bool = False) -> Kind:
        if label not in self._by_label:
            raise KeyErrorDetail("registry.unknown_kind")
        kind = self._by_label[label]
        if issue and kind.status == "retired":
            raise KeyErrorDetail("registry.retired")
        return kind

    def _read(self, binary: bytes) -> Kind:
        if not isinstance(binary, bytes) or len(binary) != 16:
            raise KeyErrorDetail("codec.shape")
        code = int.from_bytes(binary[:2]) >> 4
        if not 0 < code < LIMIT:
            raise KeyErrorDetail("registry.code_range")
        if code >= TEST_START and not self._test:
            raise KeyErrorDetail("registry.test_kind")
        if code not in self._by_code:
            raise KeyErrorDetail("registry.unknown_kind")
        if binary[6] >> 4 != 8:
            raise KeyErrorDetail("codec.version")
        if binary[8] >> 6 != 2:
            raise KeyErrorDetail("codec.variant")
        return self._by_code[code]

    def to_bytes(self, text: str) -> bytes:
        if not isinstance(text, str):
            raise KeyErrorDetail("codec.shape")
        if text.endswith(".md") or re.fullmatch(
            r"(?:[crq]-[0-9a-f]{16}|(?:[a-z][a-z0-9]*-)?[0-9a-f]{64})", text
        ):
            raise KeyErrorDetail("codec.legacy")
        if not re.fullmatch("[a-z][a-z0-9]{0,11}-[0-9a-f]{32}", text):
            raise KeyErrorDetail("codec.case" if text.lower() != text else "codec.shape")
        label, hexadecimal = text.split("-")
        binary = bytes.fromhex(hexadecimal)
        if self._read(binary) != self._lookup(label):
            raise KeyErrorDetail("codec.label_kind")
        return binary

    def to_text(self, binary: bytes) -> str:
        return self._read(binary).label + "-" + binary.hex()

    def kind(self, key: str | bytes) -> Kind:
        return self._read(self.to_bytes(key) if isinstance(key, str) else key)
