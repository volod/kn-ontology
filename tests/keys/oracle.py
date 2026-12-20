"""Separate, fixture-specific implementation. No product imports or registry interpretation."""

import hashlib
import json
import re
import unicodedata
from datetime import UTC, date, datetime

CODES = {
    "c": 1,
    "r": 2,
    "related": 3,
    "q": 4,
    "xa": 2032,
    "xt": 2033,
    "xs": 2034,
    "xd": 2035,
    "xx": 2036,
    "xz": 2047,
}
MAX = 2**53 - 1


def pack(code, digest, day=None):
    hashed = hashlib.sha256(
        b"kn-key/v1\0" + bytes([code // 256, code % 256]) + bytes.fromhex(digest)
    ).digest()
    stream = (f"{day:016b}" if day is not None else "") + "".join(f"{b:08b}" for b in hashed)
    bits = f"{code:012b}" + stream[:36] + "1000" + stream[36:48] + "10" + stream[48:110]
    return hashed.hex(), int(bits, 2).to_bytes(16)


def check(condition, error):
    if not condition:
        raise ValueError(error)


def parse(key, production=False):
    check(
        not (
            key.endswith(".md")
            or re.fullmatch(r"(?:[crq]-[a-f0-9]{16}|(?:\w+-)?[a-f0-9]{64})", key)
        ),
        "codec.legacy",
    )
    check(key.lower() == key, "codec.case")
    label, _, digits = key.partition("-")
    check(
        re.fullmatch("[a-z][a-z0-9]{0,11}", label) and re.fullmatch("[0-9a-f]{32}", digits),
        "codec.shape",
    )
    code = int(digits[:3], 16)
    check(0 < code < 2048, "registry.code_range")
    check(code < 2032 or not production, "registry.test_kind")
    check(label in CODES, "registry.unknown_kind")
    check(code == CODES[label], "codec.label_kind")
    check(digits[12] == "8", "codec.version")
    check(digits[16] in "89ab", "codec.variant")
    return label


def pairs(entries):
    check(len(dict(entries)) == len(entries), "shape.duplicate")
    return dict(entries)


def walk(value, level=0):
    check(not isinstance(value, float), "type.float")
    if isinstance(value, str):
        check("\0" not in value, "string.nul")
        check(all(unicodedata.category(ch) != "Cs" for ch in value), "string.surrogate")
    if isinstance(value, dict | list):
        check(level < 16, "shape.depth")
        if isinstance(value, dict):
            check(all(re.fullmatch("[a-z][a-z0-9_]*", k) for k in value), "shape.member_name")
        else:
            check(None not in value, "absence.null_element")
        for child in value.values() if isinstance(value, dict) else value:
            walk(child, level + 1)


def money(raw):
    check(re.fullmatch(r"-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?", raw) and raw != "-0", "decimal.form")
    check(len(raw.strip("-").replace(".", "")) <= 38, "decimal.limits")
    return raw


def utc(raw):
    check(re.search(r"(?:Z|[+-]\d\d:\d\d)$", raw), "instant.zone")
    check(raw[17:19] != "60", "instant.leap_second")
    check(not re.search(r"\.\d{7}", raw), "instant.precision")
    try:
        dt = datetime.fromisoformat(raw).astimezone(UTC)
    except ValueError as exc:
        raise ValueError("instant.calendar") from exc
    return dt.isoformat(timespec="microseconds").replace("+00:00", "Z")


def concept(label):
    check(all(unicodedata.category(ch) != "Cn" for ch in label), "string.unassigned")
    raw = unicodedata.normalize("NFC", label)
    raw = re.sub("[\u2010-\u2013]", "-", raw)
    raw = re.sub("[\u2018\u2019]", "'", raw)
    raw = re.sub("[\u201c\u201d]", '"', raw)
    result = " ".join(raw.casefold().split()).strip(" ,.;:")
    check(result, "absence.required")
    return result


def transform(label, row):
    if label == "xs":
        row["tags"] = sorted(set(row["tags"]), key=encode)
    if label == "xd":
        row["amount"] = money(row["amount"])
    if label == "xt":
        check(parse(row["subject"]) == "xa", "reference.kind")
        row["observed_at"] = utc(row["observed_at"])
        row["price"] = money(row["price"])
    if label == "c":
        row["label"] = concept(row["label"])
    if label == "r":
        check(parse(row["subject"]) == parse(row["object"]) == "c", "reference.kind")
    if label == "related":
        row["ends"] = sorted(set(row["ends"]))
        check(len(row["ends"]) == 2 and all(parse(k) == "c" for k in row["ends"]), "reference.kind")
    if label == "xx":
        check(type(row["number"]) is int, "type.boolean_integer")
        check(abs(row["number"]) <= MAX, "type.integer_range")
        check("choice" not in row or row["choice"]["type"] in ("raw", "amount"), "type.union")


FIELDS = {
    "xa": "label source_sha256",
    "xt": "observed_at price subject",
    "xs": "tags label",
    "xd": "amount",
    "c": "source_sha256 label sense",
    "r": "source_sha256 kind subject object",
    "related": "source_sha256 ends",
    "q": "source_sha256 kind reason method label block subject object",
    "xx": "number",
    "xz": "label",
}


def derive(label, raw, day=None):
    row = json.loads(raw, object_pairs_hook=pairs)
    walk(row)
    required = set(FIELDS[label].split())
    allowed = required | {"xx": {"choice", "deep"}, "q": {"relation"}}.get(label, set())
    check(row.keys() <= allowed, "shape.undeclared")
    check(all(row.get(k) is not None for k in required), "absence.required")
    row = {k: v for k, v in row.items() if v is not None}
    transform(label, row)
    canonical = encode(row)
    check(len(canonical) <= 65536, "shape.size")
    if label == "xt":
        actual = (
            date.fromisoformat(row["observed_at"][:10]).toordinal() - date(1970, 1, 1).toordinal()
        )
        check(0 <= actual < 65536, "layout.day_range")
        check(day in (actual, None), "layout.day_mismatch")
        day = actual
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    hashed, binary = pack(CODES[label], digest, day)
    return canonical, digest, hashed, label + "-" + binary.hex()


def rejection(operation, *args):
    try:
        operation(*args)
    except ValueError as exc:
        code = str(exc)
        prefix = code.split(".")[0]
        return code, {
            "reference": "Reference",
            "registry": "Registry",
            "codec": "Codec",
            "layout": "Derivation",
        }.get(prefix, "Input")
    raise AssertionError("oracle accepted negative vector")


def retained(digest, day):
    check(day is not None, "layout.day_missing")
    check(0 <= day < 65536, "layout.day_range")
    return pack(CODES["xt"], digest, day)


def extension(code, label):
    check(0 < code < 2048, "registry.code_range")
    check(label not in CODES and code not in CODES.values(), "registry.reuse")


def scoped(value):
    check(
        isinstance(value, dict)
        and set(value) == {"key", "scope"}
        and set(value["scope"]) == {"edition"},
        "reference.scope",
    )
    check(parse(value["key"]) == "xa", "reference.kind")


def chain(nodes):
    pending = set(nodes)
    while pending:
        for key in pending:
            check(set(nodes[key]) <= nodes.keys(), "reference.missing")
        roots = {k for k in pending if not pending.intersection(nodes[k])}
        check(roots, "reference.cycle")
        pending -= roots


def encode(value):
    """Independent ASCII JSON writer for the test recipes."""
    if isinstance(value, dict):
        return "{" + ",".join(encode(k) + ":" + encode(value[k]) for k in sorted(value)) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(encode, value)) + "]"
    if isinstance(value, str):
        return '"' + "".join(escape(ch) for ch in value) + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    assert isinstance(value, int)
    return str(value)


def escape(ch):
    special = dict(zip('"\\\b\f\n\r\t', '"\\bfnrt', strict=True))
    if ch in special:
        return "\\" + special[ch]
    if 32 <= ord(ch) < 127:
        return ch
    units = ch.encode("utf-16be").hex()
    return "".join("\\u" + units[i : i + 4] for i in range(0, len(units), 4))
