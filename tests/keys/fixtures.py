import json

from kn_ontology.contracts.key_registry import Kind, Member, Negative, Positive, TimePolicy, Value
from kn_ontology.keys import CORE, KeySpace

SOURCE = "b763a4d1a88d6e9f5f70aa5f94bd8ff40c49c23669c0bcafa5d023d7c9320d76"
XA = "xa-7f06fdfe23608eb497dc579f193b408c"
XT = "xt-7f151478f57586a9bdd958dd1df4cf49"
TIME = "2026-12-20T09:30:00.123456+02:00"
STRING = Value(type="string")
DEC = Value(type="decimal", digits=38)
INT = Value(type="integer")
REF = Value(type="reference", accepts=("xa",))


def member(name, value=STRING, required=True):
    return Member(name=name, field_id="test." + name, value=value, required=required)


def sample(code, label, members, data, key, **kwargs):
    return Kind(
        code=code,
        label=label,
        owner="test",
        meaning="Fixture " + label,
        members=members,
        positive=(Positive(raw=json.dumps(data), key=key),),
        negative=(Negative(raw="{}", category="absence.required", stage="Input"),),
        **kwargs,
    )


def tick(time=TIME, price="12.5"):
    return dict(observed_at=time, price=price, subject=XA)


def deep(n):
    out = INT
    for _ in range(n):
        out = Value(type="array", item=out)
    return out


def optional_members():
    scope = (member("edition"),)
    return tuple(
        member(name, rule, False)
        for name, rule in {
            "choice": Value(type="union", members=(member("raw"), member("amount", DEC))),
            "deep": deep(15),
            "flag": Value(type="boolean"),
            "big": Value(type="large_integer"),
            "raw": STRING,
            "nfc": Value(type="string", normalizer="nfc"),
            "fold": Value(type="string", normalizer="nfc_casefold"),
            "compat": Value(type="string", normalizer="nfkc_casefold"),
            "array": Value(type="array", item=INT),
            "bag": Value(type="multiset", item=INT),
            "unique": Value(type="set", item=INT),
            "when": Value(type="nanosecond"),
            "date": Value(type="date"),
            "partial": Value(type="partial_date"),
            "previous": Value(type="reference", accepts=("xx",)),
            "nested": Value(
                type="set",
                item=Value(type="object", members=(member("a"), member("b", INT, False))),
            ),
            "target": Value(type="reference", accepts=("xa",), members=scope),
            "opaque": Value(type="opaque", prefix="kn:"),
            "archive": Value(type="archive", prefix="urn:uuid:"),
            "capture": Value(
                type="union",
                members=(member("archived", Value(type="archive")), member("staged", REF)),
            ),
        }.items()
    )


TESTS = (
    sample(
        2032,
        "xa",
        (member("label"), member("source_sha256", Value(type="digest"))),
        dict(label="Perigee", source_sha256=SOURCE),
        XA,
    ),
    sample(
        2033,
        "xt",
        (
            member("observed_at", Value(type="microsecond")),
            member("price", DEC),
            member("subject", REF),
        ),
        tick(),
        XT,
        layout="T",
        time=TimePolicy(
            member="observed_at",
            source="test clock",
            precision="microsecond",
            peak_per_day=100,
            budget="fixture",
            append_heavy=True,
            immutable=True,
        ),
    ),
    sample(
        2034,
        "xs",
        (member("label"), member("tags", Value(type="set", item=STRING))),
        dict(label="Kyiv \u041a\u0438\u0457\u0432", tags=["b", "a", "b"]),
        "xs-7f22e36fa587803dbb2b67e943b49d95",
    ),
    sample(
        2035,
        "xd",
        (member("amount", DEC),),
        dict(amount="12345678901234567890.123456789012345671"),
        "xd-7f319d500e768850883ac5e054665287",
    ),
    sample(
        2036,
        "xx",
        (member("number", INT), *optional_members()),
        dict(number=1),
        "xx-7f4fd19eb97c8da0a7d9d6480a1d8330",
    ),
    sample(
        2047, "xz", (member("label"),), dict(label="last"), "xz-7ff34b54335f8b499f569229680c3960"
    ),
)
K = KeySpace(CORE.extend(*TESTS), test_mode=True)


def example(label):
    """A well-formed production key of a kind: its registered positive vector."""
    return next(kind.positive[0].key for kind in CORE.kinds if kind.label == label)
