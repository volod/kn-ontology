import json
from dataclasses import replace

import pytest

from kn_ontology import keys
from kn_ontology.contracts.key_registry import Value
from kn_ontology.keys import CORE, KeyErrorDetail, KeySpace, Record
from tests.keys.fixtures import REF, SOURCE, TESTS, XA, XT, K, tick
from tests.keys.test_canonical import concept, mixed


def test_evolution():
    a, b = concept("alpha"), concept("beta")
    assert a != concept("alpha#1") != concept("alpha", "2" * 64) != a
    assert a == concept("ALPHA")
    assert K.derive("related", dict(source_sha256=SOURCE, ends=[a.text, b.text])) == K.derive(
        "related", dict(source_sha256=SOURCE, ends=[b.text, a.text])
    )
    assert K.derive(
        "r", dict(source_sha256=SOURCE, kind="broader", subject=a.text, object=b.text)
    ) != K.derive("r", dict(source_sha256=SOURCE, kind="broader", subject=b.text, object=a.text))
    with pytest.raises(KeyErrorDetail):
        K.derive("related", dict(source_sha256=SOURCE, ends=[a.text, a.text]))
    rows = [
        dict(source_sha256=SOURCE, label=name, sense=ch * 64)
        for name, ch in (("alpha", "1"), ("alpha", "2"))
    ]
    before = [K.derive("c", row).text for row in rows]
    rows.insert(0, dict(rows[0], sense="3" * 64))
    after = [K.derive("c", row).text for row in rows]
    assert after[1:] == before and after[0] not in before
    old = dict(rows[1], citation="A")
    new = dict(rows[1], citation="B", description="C", display="D")
    for source in old, new:
        projection = {k: source[k] for k in ("label", "source_sha256", "sense")}
        assert KeySpace().derive("c", projection) == a


def test_references():
    assert K.reference(REF, K.to_bytes(XA)) == XA
    assert K.reference(REF, XA, fields=dict(label="Perigee", source_sha256=SOURCE)) == XA
    scoped = Value(
        type="reference",
        accepts=("xa",),
        members=next(m.value.members for m in TESTS[4].members if m.name == "target"),
    )
    target = dict(key=XA, scope=dict(edition="one"))
    assert K.reference(scoped, target, scope=target["scope"]) == XA
    assert mixed(target=target) != mixed(target=dict(key=XA, scope={"edition": "two"}))
    for wrong in (XA, dict(key=XA, scope={}), dict(key=XA, scope={"edition": "two"})):
        with pytest.raises(KeyErrorDetail, match="scope"):
            K.reference(scoped, wrong, scope=target["scope"])
    with pytest.raises(KeyErrorDetail, match="kind"):
        K.reference(REF, XT)
    with pytest.raises(KeyErrorDetail, match="kind"):
        mixed(target=dict(target, key=XT))
    with pytest.raises(KeyErrorDetail, match="scope"):
        K.reference(REF, target)
    rule = Value(type="reference", accepts=("xt",))
    with pytest.raises(KeyErrorDetail, match="mismatch"):
        K.reference(rule, XT, fields=tick("2020-03-01T00:00:00Z"))
    with pytest.raises(KeyErrorDetail, match="mismatch"):
        K.reference(rule, XT, fields=tick(price="1"))


def test_chain():
    a = K.derive("xx", {"number": 1}).text
    b = K.derive("xx", {"number": 2, "previous": a}).text
    K.check_dependencies({b: [a], a: []})
    for graph in ({a: [a]}, {a: [b], b: [a]}):
        with pytest.raises(KeyErrorDetail, match="cycle"):
            K.check_dependencies(graph)
    with pytest.raises(KeyErrorDetail, match="missing"):
        K.check_dependencies({a: [b]})


def test_conflict(monkeypatch):
    a = concept("ALPHA")
    row = Record(a.text, json.loads(a.canonical))
    other = replace(row, fields=dict(row.fields, label="Alpha"))
    digest = Record(a.text, digest=a.digest)
    assert K.reconcile([digest, row, other]) == {a.text: b""}
    for bad in [
        Record(a.text),
        replace(digest, digest=SOURCE),
        replace(row, fields=dict(row.fields, label="wrong")),
        replace(row, attributes=b"x"),
    ]:
        with pytest.raises(KeyErrorDetail):
            K.reconcile([row, bad])
    monkeypatch.setattr(keys, "_pack", lambda *args: (a.hash_hex, K.to_bytes(a.text)))
    original = K.reconcile([row])
    for bad in (
        replace(row, fields=dict(row.fields, label="beta")),
        replace(digest, digest=SOURCE),
    ):
        with pytest.raises(KeyErrorDetail, match="conflict"):
            original.update(K.reconcile([row, other, bad]))
    assert original == {a.text: b""}


def test_attributes():
    def registry(policy, authority=None):
        kind = TESTS[0].model_copy(update=dict(attributes=policy, authority=authority))
        return KeySpace(CORE.extend(kind), test_mode=True)

    row = Record(XA, json.loads(TESTS[0].positive[0].raw), attributes=b"x")
    other = replace(row, attributes=b"y")
    assert registry("first-seen").reconcile([row, other])[XA] == b"x"
    with pytest.raises(KeyErrorDetail, match="writer"):
        registry("writer", "owner").reconcile([row])
    assert (
        registry("writer", "owner").reconcile([replace(r, writer="owner") for r in [row, other]])[
            XA
        ]
        == b"y"
    )
    space = registry("aggregate", "min")
    assert space.reconcile([other, row], aggregators={"min": min})[XA] == b"x"
    with pytest.raises(KeyErrorDetail, match="aggregate"):
        space.reconcile([row, other])


def test_digest_provenance():
    import hashlib

    a = concept("alpha")
    assert K.from_digest("c", a.digest) == a.text
    spaced = json.dumps(json.loads(a.canonical)).encode()
    wrong = hashlib.sha256(spaced).hexdigest()
    with pytest.raises(KeyErrorDetail, match="mismatch"):
        K.reconcile([Record(a.text, json.loads(a.canonical), digest=wrong)])
    with pytest.raises(KeyErrorDetail, match="noncanonical"):
        K.from_canonical("c", spaced)
    with pytest.raises(KeyErrorDetail, match="legacy"):
        K.to_bytes("c-" + "1" * 16)
