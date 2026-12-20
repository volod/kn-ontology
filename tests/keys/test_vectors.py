import json
import re
from decimal import Decimal, localcontext
from pathlib import Path
from uuid import UUID

import pytest

from kn_ontology.keys import CORE, KeyErrorDetail, KeySpace
from kn_ontology.keys._codec import _pack
from tests.keys import oracle
from tests.keys.fixtures import XA, XT, K, tick

PROD = KeySpace(CORE)


def check(label, raw, key):
    canonical, digest, h, text = oracle.derive(label, raw)
    assert text == key
    result = K.derive(label, K.parse_input(raw))
    assert (result.canonical, result.digest, result.hash_hex, result.text) == (
        canonical.encode(),
        digest,
        h,
        text,
    )
    assert K.from_canonical(label, result.canonical) == result
    assert K.from_digest(label, digest, day=result.day) == text
    assert K.to_bytes(text) == UUID(text.split("-")[1]).bytes
    assert K.to_text(K.to_bytes(text)) == key
    assert K.kind(key).label == K.kind(K.to_bytes(key)).label == label
    return result


def test_registered_vectors():
    for kind in K.registry.kinds:
        for vector in kind.positive:
            check(kind.label, vector.raw, vector.key)
        for bad in kind.negative:
            reject_input(kind.label, bad.raw, bad.category, bad.stage)


def test_spec_v1_to_v7():
    spec = (
        (Path(__file__).parents[2] / "docs/design/identifiers.md")
        .read_text()
        .split("## Example vectors")[1]
    )
    vectors = re.findall(
        r"input  (.+)\n(?:D      (.+)\nH      (.+)\n)?key    (.+)\ntext   (.+)", spec
    )
    assert len(vectors) == 5
    for raw, d, h, key, text in vectors:
        found = check(text[:2], raw, text)
        assert found.canonical == raw.encode()
        assert UUID(key).bytes == K.to_bytes(text)
        if d:
            assert (d, h) == (found.digest, found.hash_hex)
    boundaries = re.findall(r"(\S+)  day (\d+)  (xt-\w+)", spec)
    assert len(boundaries) == 2
    for time, day, text in boundaries:
        assert check("xt", json.dumps(tick(time, "1")), text).day == int(day)
    d, h, key = re.findall(r"D      (.+)\nH      (.+)\nkey    (.+)", spec)[-1]
    assert _pack(0x123, d, None) == oracle.pack(0x123, d) == (h, UUID(key).bytes)
    assert K.derive("xt", dict(tick(), price=Decimal("12.50"))).text == XT


def reject_input(label, raw, category, stage):
    assert oracle.rejection(oracle.derive, label, raw) == (category, stage)
    with pytest.raises(KeyErrorDetail) as exc:
        K.derive(label, K.parse_input(raw))
    assert (exc.value.category, exc.value.stage) == (category, stage)


@pytest.mark.parametrize(
    ("label", "raw", "category"),
    [
        ("xx", '{"number":1,"\\u006eumber":2}', "shape.duplicate"),
        ("xx", '{"number":1,"a-b":2}', "shape.member_name"),
        ("xx", '{"number":1,"new":2}', "shape.undeclared"),
        ("xx", '{"number":true}', "type.boolean_integer"),
        ("xx", '{"number":9007199254740992}', "type.integer_range"),
        ("xx", '{"number":1,"choice":{"type":"bad","value":"1"}}', "type.union"),
        ("xx", '{"number":1,"deep":' + "[" * 16 + "0" + "]" * 16 + "}", "shape.depth"),
        ("xz", json.dumps({"label": "x" * 65525}), "shape.size"),
        ("xs", '{"tags":[null],"label":"x"}', "absence.null_element"),
        ("xz", r'{"label":"\ud800"}', "string.surrogate"),
        ("xz", r'{"label":"\u0000"}', "string.nul"),
        ("xd", '{"amount":"-0"}', "decimal.form"),
        ("xd", json.dumps({"amount": "1" * 39}), "decimal.limits"),
        *(
            ("xx", '{"number":' + v + "}", "type.float")
            for v in ("1.0", "1e0", "NaN", "Infinity", "-Infinity")
        ),
        *(
            ("xt", json.dumps(tick(t)), "instant." + category)
            for t, category in [
                ("2026-10-25T03:30:00", "zone"),
                ("2026-12-20T10:00:60Z", "leap_second"),
                ("2026-12-20T01:02:03.1234567Z", "precision"),
                ("2026-02-29T10:00:00Z", "calendar"),
            ]
        ),
    ],
)
def test_negative_input(label, raw, category):
    reject_input(label, raw, category, "Input")


@pytest.mark.parametrize(
    ("key", "category"),
    [
        (XA.upper(), "codec.case"),
        (XA[:-1] + "C", "codec.case"),
        ("xt" + XA[2:], "codec.label_kind"),
        ("zz" + XA[2:], "registry.unknown_kind"),
        ("xa-800" + XA[6:], "registry.code_range"),
        *((s, "codec.legacy") for s in ("c-" + "a" * 16, "f" * 64, "id-" + "f" * 64, "old.md")),
        *(
            (s, "codec.shape")
            for s in (
                " " + XA,
                XA + "\n",
                XA[:12],
                XA[3:],
                "{" + XA + "}",
                "urn:uuid:" + XA,
                str(UUID(XA[3:])),
            )
        ),
        *(
            (
                f"xa-{int(XA[3:], 16) ^ (1 << i):032x}",
                "codec.version" if i >= 76 else "codec.variant",
            )
            for i in (62, 63, 76, 77, 78, 79)
        ),
    ],
)
def test_bad_codec(key, category):
    stage = "Registry" if category.startswith("registry") else "Codec"
    assert oracle.rejection(oracle.parse, key) == (category, stage)
    with pytest.raises(KeyErrorDetail) as exc:
        K.to_bytes(key)
    assert exc.value.category == category
    assert exc.value.stage == ("Registry" if category.startswith("registry") else "Codec")


def test_order():
    values = [K.to_bytes(K.derive("xz", {"label": str(i)}).text) for i in range(500)]
    values.extend(K.to_bytes(v.key) for k in K.registry.kinds for v in k.positive)

    def signed(key):
        return (int.from_bytes(key[:8], signed=True), int.from_bytes(key[8:], signed=True))

    assert sorted(values) == sorted(values, key=signed)
    for bad in (b"\x80" + values[0][1:], bytes(16)):
        with pytest.raises(KeyErrorDetail, match=r"registry\.code_range"):
            K.to_text(bad)
    with pytest.raises(KeyErrorDetail, match=r"registry\.test_kind"):
        PROD.to_bytes(XA)
    assert oracle.rejection(oracle.parse, XA, True) == ("registry.test_kind", "Registry")


def test_exact_decimals():
    for precision in (1, 12, 38):
        with localcontext() as ctx:
            ctx.prec = precision
            for suffix, key in (
                ("1", "xd-7f319d500e768850883ac5e054665287"),
                ("2", "xd-7f34f7553eac83348844df5817a6757a"),
            ):
                assert (
                    K.derive(
                        "xd", {"amount": Decimal("12345678901234567890.12345678901234567" + suffix)}
                    ).text
                    == key
                )


def test_rejection_stages():
    from kn_ontology.contracts.key_registry import Value
    from tests.keys.fixtures import TESTS, member

    scoped = Value(type="reference", accepts=("xa",), members=(member("edition"),))
    digest = K.derive("xt", tick()).digest
    assert oracle.rejection(oracle.extension, 2032, "new") == ("registry.reuse", "Registry")
    with pytest.raises(ValueError, match="reuse"):
        CORE.extend(TESTS[0], TESTS[0])
    cases = [
        (
            "layout.day_missing",
            "Derivation",
            oracle.retained,
            (digest, None),
            K.from_digest,
            ("xt", digest),
        ),
        ("reference.scope", "Reference", oracle.scoped, (XA,), K.reference, (scoped, XA)),
        (
            "reference.missing",
            "Reference",
            oracle.chain,
            ({XA: [XT]},),
            K.check_dependencies,
            ({XA: [XT]},),
        ),
        (
            "reference.cycle",
            "Reference",
            oracle.chain,
            ({XA: [XA]},),
            K.check_dependencies,
            ({XA: [XA]},),
        ),
    ]
    for category, stage, second, args, product, values in cases:
        assert oracle.rejection(second, *args) == (category, stage)
        with pytest.raises(KeyErrorDetail) as exc:
            product(*values)
        assert (exc.value.category, exc.value.stage) == (category, stage)
    reject_input("xt", json.dumps(dict(tick(), subject=XT)), "reference.kind", "Reference")
    assert oracle.rejection(oracle.derive, "xt", json.dumps(tick()), 1) == (
        "layout.day_mismatch",
        "Derivation",
    )
    with pytest.raises(KeyErrorDetail) as exc:
        K.derive("xt", tick(), day=1)
    assert (exc.value.category, exc.value.stage) == ("layout.day_mismatch", "Derivation")


def test_signed_halves_all_codes():
    from tests.keys.fixtures import SOURCE

    values = [_pack(code, SOURCE, day)[1] for code in range(1, 2048) for day in (None, 0, 65535)]

    def signed(value):
        return int.from_bytes(value[:8], signed=True), int.from_bytes(value[8:], signed=True)

    assert sorted(values) == sorted(values, key=signed)
