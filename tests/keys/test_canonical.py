import json
import uuid
from decimal import Decimal
from itertools import permutations

import pytest

from kn_ontology.keys import KeyErrorDetail
from tests.keys import oracle
from tests.keys.fixtures import SOURCE, XA, K, tick
from tests.keys.test_vectors import reject_input


def mixed(**fields):
    return K.derive("xx", {"number": 1, **fields}).canonical


def concept(label, sense="1" * 64):
    return K.derive("c", dict(label=label, sense=sense, source_sha256=SOURCE))


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (("1.50", "1.5", "1.500"), "1.5"),
        (("100", "100.0", "100.000", "1E2"), "100"),
        (("0.00100", "1E-3"), "0.001"),
        (("-0.00", "0"), "0"),
        (("-0.10", "-0.1000"), "-0.1"),
    ],
)
def test_decimals(values, expected):
    expected_key = K.derive("xd", dict(amount=expected))
    assert all(K.derive("xd", dict(amount=Decimal(v))) == expected_key for v in values)
    for amount in ("1e9999999", "1e-9999999", "NaN", "Infinity"):
        with pytest.raises(KeyErrorDetail, match="decimal"):
            K.derive("xd", dict(amount=Decimal(amount)))


def test_types():
    assert mixed(big=str(2**90), number=-(2**53 - 1), flag=False)
    assert mixed(choice={"type": "raw", "value": "1"}) != mixed(
        choice={"type": "amount", "value": "1"}
    )
    assert mixed(opaque="kn:01234567-89ab-7def-8123-0123456789ab")
    for fields in (
        dict(flag=1),
        dict(big="01"),
        dict(big="-0"),
        dict(number=1.0),
        dict(raw=b"hi"),
        dict(date="2000-02-30"),
        dict(date="2000"),
        dict(opaque="kn:" + XA),
        dict(choice={}),
        dict(deep=[float("inf")]),
        dict(number=None),
        dict(array=[True]),
    ):
        with pytest.raises(KeyErrorDetail):
            mixed(**fields)
    assert mixed(date="2026-01-01") != mixed(when="2026-01-01T00:00:00Z")
    with pytest.raises(KeyErrorDetail):
        K.from_canonical("xx", b'{"number": 1}')
    with pytest.raises(KeyErrorDetail):
        K.derive("xa", dict(label="test", source_sha256=SOURCE.upper()))


def test_archive_identity():
    capture = uuid.uuid5(uuid.NAMESPACE_URL, "planted capture")
    raw = json.dumps({"number": 1, "archive": capture.urn})
    identity = K.derive("xx", K.parse_input(raw))
    assert identity.canonical == b'{"archive":"%s","number":1}' % capture.urn.encode()
    assert oracle.derive("xx", raw)[3] == identity.text
    wrong_variant = capture.urn[:28] + "c" + capture.urn[29:]
    for other in (
        str(capture),
        capture.urn.upper(),
        "urn:uuid:" + str(capture).upper(),
        "urn:uuid:" + capture.hex,
        capture.urn + "\n",
        " " + capture.urn,
        wrong_variant,
        uuid.uuid3(uuid.NAMESPACE_URL, "planted capture").urn,
        "urn:uuid:01234567-89ab-7def-8123-0123456789ab",
    ):
        reject_input("xx", json.dumps({"number": 1, "archive": other}), "type.union", "Input")
    # A union keeps an archived capture apart from a keyed one and refuses the other's form.
    assert mixed(capture={"type": "archived", "value": str(capture)})
    assert mixed(capture={"type": "staged", "value": XA})
    for bad in (
        {"type": "archived", "value": XA},
        {"type": "archived", "value": capture.urn},
        {"type": "staged", "value": str(capture)},
    ):
        with pytest.raises(KeyErrorDetail):
            mixed(capture=bad)
    with pytest.raises(KeyErrorDetail, match=r"type\.union"):
        mixed(opaque="kn:" + str(capture))


def test_collections():
    inputs = ([1, 2], [2, 1], [1, 1, 2])
    assert len({mixed(array=v) for v in inputs}) == 3
    assert len({mixed(unique=v) for v in inputs}) == 1
    assert mixed(bag=inputs[0]) == mixed(bag=inputs[1]) != mixed(bag=inputs[2])
    assert mixed() == mixed(raw=None, unique=None)
    assert len({mixed(), mixed(raw=""), mixed(unique=[])}) == 3
    assert mixed(unique=[2, 10, 2]) == b'{"number":1,"unique":[10,2]}'
    rows = [{"a": "a", "b": None}, {"b": 2, "a": "b"}, {"a": "a"}]
    expected = mixed(nested=[{"a": "a"}, {"a": "b", "b": 2}])
    assert all(mixed(nested=list(items)) == expected for items in permutations(rows))
    with pytest.raises(KeyErrorDetail, match="undeclared"):
        mixed(nested=[{"a": "a", "new": None}])
    with pytest.raises(KeyErrorDetail, match="float"):
        mixed(nested=[{"a": "a", "b": 1}, {"a": "a", "b": 1.0}])


def test_unicode():
    assert mixed(raw="e\u0301") != mixed(raw="\xe9")
    assert mixed(nfc="e\u0301") == mixed(nfc="\xe9")
    assert mixed(fold="\xdf\u0130\u03c2") == mixed(fold="ssi\u0307\u03c3")
    assert mixed(compat="\u00ad\uff21\u212a\u200b") == mixed(compat="ak")
    assert concept(",The A\u2013B\u2019s...") == concept("the a-b's")
    assert json.loads(concept("A\x1c\u01f0").canonical)["label"] == "a j\u030c"
    assert mixed(raw="\x7f/\U0001f600") == rb'{"number":1,"raw":"\u007f/\ud83d\ude00"}'
    for char in ("\u0378", "\U0001fae9"):
        assert mixed(raw=char)
        with pytest.raises(KeyErrorDetail, match="unassigned"):
            mixed(nfc=char)
    reject_input(
        "c",
        json.dumps(dict(label="\u0378", source_sha256=SOURCE, sense=SOURCE)),
        "string.unassigned",
        "Input",
    )
    with pytest.raises(KeyErrorDetail, match="required"):
        concept(",...")


def test_limits():
    assert len(K.derive("xz", dict(label="x" * 65524)).canonical) == 65536
    nested = 1
    for _ in range(15):
        nested = [nested]
    assert mixed(deep=nested)
    with pytest.raises(KeyErrorDetail, match="depth"):
        mixed(deep=[nested])
    with pytest.raises(KeyErrorDetail, match="duplicate"):
        K.parse_input('{"a":{"b":null,"b":0}}')


def test_instants():
    assert K.derive("xt", tick()) == K.derive("xt", tick("2026-12-20T07:30:00.123456Z"))
    assert b".500000Z" in K.derive("xt", tick("2026-12-20T10:00:00.5Z")).canonical
    assert b"2026-01-01T23:00:00.123456789Z" in mixed(when="2026-01-02T01:00:00.123456789+02:00")
    for suffix in (".0000000001Z", "-12:60", "Z\n", "+24:00", ""):
        with pytest.raises(KeyErrorDetail, match="instant"):
            mixed(when="2026-01-02T01:00:00" + suffix)


def test_day():
    for time in ("1970-01-01T00:15:00+01:00", "2149-06-06T23:30:00-01:00"):
        reject_input("xt", json.dumps(tick(time)), "layout.day_range", "Derivation")
    for day, time in ((0, "1970-01-01T00:00:00Z"), (65535, "2149-06-06T23:59:59Z")):
        found = K.derive("xt", tick(time))
        assert found.day == day
        assert K.from_digest("xt", found.digest, time=time) == found.text
        assert K.derive("xt", tick(time), day=day) == found
        with pytest.raises(KeyErrorDetail, match="day_mismatch"):
            K.from_digest("xt", found.digest, day=1, time=time)
        with pytest.raises(KeyErrorDetail, match="day_missing"):
            K.from_digest("xt", found.digest)
        assert (
            ((0x7F1 << 16) + day) << 100
            <= int.from_bytes(K.to_bytes(found.text))
            < ((0x7F1 << 16) + day + 1) << 100
        )
    for bad in (-1, 65536, True):
        with pytest.raises(KeyErrorDetail, match="day_range"):
            K.from_digest("xt", SOURCE, day=bad)
    with pytest.raises(KeyErrorDetail, match="day_mismatch"):
        K.from_digest("xa", SOURCE, day=0)


def test_last_day():
    from uuid import UUID

    from kn_ontology.keys._codec import _pack
    from tests.keys.oracle import pack

    for code in (0x7F0, 0x7F1):
        bounds = [((code << 16) + day) << 100 for day in (0, 65535, 65536)]
        _, binary = _pack(code, SOURCE, 65535)
        assert binary == pack(code, SOURCE, 65535)[1]
        assert bounds[1] <= int.from_bytes(binary) < bounds[2] == (code + 1) << 116
        if code == 0x7F1:
            assert [UUID(int=b).hex for b in bounds] == [
                "7f1" + "0" * 29,
                "7f1ffff" + "0" * 25,
                "7f2" + "0" * 29,
            ]
    before = K.derive("xt", tick("2026-12-19T23:59:59.999999Z", "1"))
    after = K.derive("xt", tick("2026-12-20T00:00:00Z", "1"))
    assert before.text != after.text and after.day == before.day + 1
    assert K.from_digest("xt", before.digest, day=before.day) == before.text


def test_partial_dates_and_extremes():
    assert mixed(partial={"precision": "year", "value": "2000"}) != mixed(
        partial={"precision": "month", "value": "2000-01"}
    )
    for value in ("2000-13", "2000-01-01", "2000"):
        with pytest.raises(KeyErrorDetail):
            mixed(partial={"precision": "month", "value": value})
    with pytest.raises(KeyErrorDetail, match="integer_range"):
        K.parse_input('{"number":' + "9" * 5000 + "}")


def test_manual_encoding():
    from tests.keys.oracle import encode

    label = '"\\\n\f\t\r\b\x1c\x7f\U0001f600'
    assert K.canonical("xz", dict(label=label)) == encode(dict(label=label)).encode()
