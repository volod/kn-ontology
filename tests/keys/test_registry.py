import re

import pytest

from kn_ontology.keys import CORE, KeyErrorDetail, KeySpace, key_pattern
from tests.keys.fixtures import TESTS


def test_refusals():
    first = TESTS[0]
    for edit, category in [
        (dict(code=2048), "code_range"),
        (dict(code=0), "code_range"),
        (dict(code=1), "reuse"),
        (dict(label="c", positive=CORE.kinds[0].positive), "reuse"),
        (dict(code=256), "code_range"),
    ]:
        with pytest.raises(ValueError, match=r"registry\." + category):
            CORE.extend(first.model_copy(update=edit))
    with pytest.raises(ValueError, match=r"registry\.test_kind"):
        KeySpace(CORE.extend(first))


def test_manifest():
    from jsonschema.validators import validator_for

    from kn_ontology.contracts.catalog import EXTENSION_FAMILIES, json_schema
    from kn_ontology.contracts.key_registry import Registry

    base, archive = (
        validator_for(schema)(schema)
        for schema in (
            json_schema(f) for f in EXTENSION_FAMILIES if f.schema_id == "kn-ontology.key-registry"
        )
    )
    released, extended = (r.model_dump(mode="json") for r in (CORE, CORE.extend(*TESTS)))
    assert (released["schema_version"], extended["schema_version"]) == ("1.0.0", "1.1.0")
    assert base.is_valid(released) and archive.is_valid(extended)
    assert not base.is_valid(extended) and not archive.is_valid(released)
    relabelled = {**extended, "schema_version": "1.0.0"}
    assert not base.is_valid(relabelled) and not archive.is_valid(relabelled)
    assert Registry.model_validate_json(CORE.canonical()) == CORE
    assert CORE.digest == "7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff"
    assert CORE.extend(*TESTS).digest == CORE.extend(*reversed(TESTS)).digest != CORE.digest
    with pytest.raises(ValueError, match="unverified"):
        CORE.verify(CORE, "0" * 64)


def test_registry_version_follows_its_types():
    from kn_ontology.contracts.key_registry import Registry, Value
    from tests.keys.fixtures import member

    plain = CORE.extend(TESTS[0])
    assert plain.schema_version == "1.0.0"
    archive = Value(type="archive", prefix="urn:uuid:")
    for rule in (
        archive,
        Value(type="set", item=archive),
        Value(type="object", members=(member("fetch", archive),)),
        Value(type="union", members=(member("fetch", archive), member("raw"))),
        Value(type="reference", accepts=("xa",), members=(member("fetch", archive),)),
    ):
        optional = member("capture", rule, required=False)
        kind = TESTS[0].model_copy(update=dict(members=(*TESTS[0].members, optional)))
        merged = CORE.extend(kind)
        assert merged.schema_version == "1.1.0"
        assert Registry.read(merged.canonical(), merged.digest) == merged
        merged.verify(CORE, CORE.digest)
        with pytest.raises(ValueError, match="schema version"):
            Registry(ranges=merged.ranges, kinds=merged.kinds)
    with pytest.raises(ValueError, match="schema version"):
        Registry(schema_version="1.1.0", ranges=plain.ranges, kinds=plain.kinds)


def test_pattern_accepts_exactly_the_named_kinds():
    space = KeySpace(CORE.extend(*TESTS), test_mode=True)
    keys = {k.label: k.positive[0].key for k in space.registry.kinds}
    pattern = key_pattern("xa", "c", registry=space.registry)
    assert {label for label, key in keys.items() if re.search(pattern, key)} == {"xa", "c"}
    assert key_pattern("c", "refc", registry=space.registry) == key_pattern("c", "refc")
    for flipped in (keys["xa"].replace("8eb4", "7eb4"), keys["xa"].replace("97dc", "c7dc")):
        assert flipped != keys["xa"] and not re.search(pattern, flipped)
    assert not re.search(pattern, keys["xa"].replace("xa-7f0", "xa-7f1"))
    with pytest.raises(KeyErrorDetail, match=r"registry\.unknown_kind"):
        key_pattern("xa")


def test_retirement():
    from kn_ontology.contracts.key_registry import Registry

    first, *rest = CORE.kinds
    retired = Registry(
        kinds=(first.model_copy(update=dict(status="retired", successors=("q",))), *rest)
    )
    space = KeySpace(retired)
    key = first.positive[0].key
    assert space.kind(key).status == "retired"
    assert space.to_text(space.to_bytes(key)) == key
    with pytest.raises(ValueError, match="retired"):
        space.derive("c", {})
    with pytest.raises(ValueError, match="retired"):
        space.from_digest("c", "a" * 64)
    with pytest.raises(ValueError, match="reuse"):
        KeySpace(CORE, history=[retired])


def test_extensions():
    from kn_ontology.contracts.key_registry import Allocation, Positive
    from tests.keys import oracle
    from tests.keys.fixtures import K

    def extension(code, owner, label):
        raw = TESTS[0].positive[0].raw
        digest = K.derive("xa", K.parse_input(raw)).digest
        key = label + "-" + oracle.pack(code, digest)[1].hex()
        return TESTS[0].model_copy(
            update=dict(label=label, code=code, owner=owner, positive=(Positive(raw=raw, key=key),))
        )

    a = extension(256, "book-ocr", "page")
    b = extension(512, "kn-event-horizon", "page")
    with pytest.raises(ValueError, match="reuse"):
        CORE.extend(a, b)
    history = CORE.extend(a)
    for changed in (
        a.model_copy(update=dict(meaning="different")),
        extension(256, "book-ocr", "other"),
    ):
        with pytest.raises(ValueError, match="reuse"):
            KeySpace(CORE.extend(changed), history=[history])
    extra = extension(1024, "extra", "line")
    allocation = Allocation(first=1024, last=1025, owner="extra")
    with pytest.raises(ValueError, match="code_range"):
        CORE.extend(extra)
    larger = CORE.extend(extra, a, allocations=(allocation,))
    space = KeySpace(larger, history=[history])
    assert space.kind(a.positive[0].key) == a
    with pytest.raises(ValueError, match="missing allocation"):
        history.verify(larger, larger.digest)
    with pytest.raises(ValueError, match="overlapping"):
        larger.extend(allocations=(allocation,))
    with pytest.raises(ValueError, match="code_range"):
        CORE.extend(allocations=(allocation.model_copy(update={"owner": "test"}),))


def test_bad_recipes():
    from kn_ontology.contracts.key_registry import Registry, Value
    from tests.keys.fixtures import REF, member

    first = TESTS[0]
    for options in (
        dict(type="string", digits=5),
        dict(type="array"),
        dict(type="union"),
        dict(type="object"),
        dict(type="reference"),
    ):
        with pytest.raises(ValueError):
            Value(**options)
    for update in (
        dict(layout="T"),
        dict(attributes="writer"),
        dict(members=(member("a"), member("a"))),
        dict(members=(member("a", REF),)),
        dict(members=(member("a", Value(type="reference", accepts=("zz",))),)),
    ):
        with pytest.raises(ValueError):
            CORE.extend(first.model_copy(update=update))
    with pytest.raises(ValueError, match="identifying instant"):
        CORE.extend(first, TESTS[1].model_copy(update=dict(members=first.members)))
    with pytest.raises(ValueError, match="normalizer"):
        Registry(kinds=CORE.kinds, tables_sha256="b" * 64)
    for changes in (
        dict(positive=(first.positive[0].model_copy(update=dict(raw="{}")),)),
        dict(negative=(first.negative[0].model_copy(update=dict(stage="Codec")),)),
    ):
        with pytest.raises(ValueError, match="vector"):
            KeySpace(CORE.extend(first.model_copy(update=changes)), test_mode=True)


def test_new_recipe():
    from kn_ontology.contracts.key_registry import Registry, Value
    from tests.keys.fixtures import member

    first, *rest = CORE.kinds
    for members in (
        (*first.members, member("extra", required=False)),
        (
            first.members[0],
            member("label", Value(type="string", normalizer="nfc")),
            first.members[2],
        ),
    ):
        changed = first.model_copy(update=dict(members=members))
        with pytest.raises(ValueError, match="reuse"):
            KeySpace(Registry(kinds=(changed, *rest)))


def test_pinned_read():
    from kn_ontology.contracts.key_registry import Registry

    assert Registry.read(CORE.canonical(), CORE.digest) == CORE
    for raw in (CORE.canonical() + b"\n", b'{"schema_version":"2.0.0",' + CORE.canonical()[1:]):
        with pytest.raises(ValueError):
            Registry.read(raw, CORE.digest)
    with pytest.raises(ValueError):
        Registry.read(CORE.canonical(), "f" * 64)
