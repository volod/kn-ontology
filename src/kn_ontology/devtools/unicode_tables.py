"""Reproduce the key scheme's Unicode 15.0 tables with CPython 3.12."""

import json
import unicodedata
from pathlib import Path

# Default_Ignorable_Code_Point from DerivedCoreProperties 15.0.
_IGNORED = (
    (0xAD, 0xAD),
    (0x34F, 0x34F),
    (0x61C, 0x61C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def _compat(ch: str) -> str:
    if any(a <= ord(ch) <= b for a, b in _IGNORED):
        return ""
    while True:
        result = unicodedata.normalize("NFKC", ch.casefold())
        if result == ch:
            return ch
        ch = result


def generate() -> bytes:
    if unicodedata.unidata_version != "15.0.0":
        raise RuntimeError("Use CPython 3.12")
    changes = []
    assigned = False
    fold = {}
    compat = {}
    spaces = ""
    for code in range(0x110000):
        char = chr(code)
        if (unicodedata.category(char) != "Cn") != assigned:
            assigned = not assigned
            changes.append(code)
        if not assigned:
            continue
        if char.isspace():
            spaces += char
        if char.casefold() != char:
            fold[char] = char.casefold()
        if (mapped := _compat(char)) != char:
            compat[char] = mapped
    return json.dumps([changes, spaces, fold, compat], separators=(",", ":")).encode("ascii")


if __name__ == "__main__":
    (Path(__file__).parents[1] / "keys" / "unicode15.json").write_bytes(generate())
