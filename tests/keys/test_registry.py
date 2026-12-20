import pytest

from kn_ontology.keys import CORE, KeySpace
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

    schema = json_schema(
        next(f for f in EXTENSION_FAMILIES if f.schema_id == "kn-ontology.key-registry")
    )
    validator_for(schema)(schema).validate(CORE.model_dump(mode="json"))
    assert Registry.model_validate_json(CORE.canonical()) == CORE
    assert CORE.digest == "6f5fa95aa88557a767003f3f45a53ac9606497079905a62a1cbc6c0ea8d1661c"
    assert CORE.extend(*TESTS).digest == CORE.extend(*reversed(TESTS)).digest != CORE.digest
    with pytest.raises(ValueError, match="unverified"):
        CORE.verify(CORE, "0" * 64)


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
