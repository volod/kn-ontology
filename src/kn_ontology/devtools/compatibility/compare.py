"""Compare a library capture to a release baseline.

Additions pass: a new module, name, member, keyword parameter with a default, enum member, or
literal value, a new extension family, and a new output that the baseline does not hold. Every
other difference is a finding: a removed or retyped name, a narrowed call, a changed constant, a
changed default catalog, a changed schema digest, and a changed concept ID, evidence locator, or
output digest.
"""

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import cast

from kn_ontology.devtools.compatibility.outputs import digest

# Compared capture sections; `identity` only names the install that produced a capture.
SECTIONS = ("surface", "catalog", "extensions", "outputs")
POSITIONAL = ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD")
VARIADIC = ("VAR_POSITIONAL", "VAR_KEYWORD")
# A parameter may widen to one a caller can pass either way.
WIDENED = "POSITIONAL_OR_KEYWORD"

Capture = Mapping[str, object]


def compare(release: Capture, current: Capture) -> list[str]:
    """Each way the current capture breaks the release, as ``place: problem``.

    Only the sections the release holds are compared, so a partial baseline checks just those.
    """
    findings = [
        f"{name}: missing from the capture"
        for name in SECTIONS
        if name in release and name not in current
    ]
    if "surface" in release and "surface" in current:
        findings.extend(_surface(_table(release, "surface"), _table(current, "surface")))
    for name, exact in (("catalog", True), ("extensions", False), ("outputs", False)):
        if name in release and name in current:
            findings.extend(_differences(name, release[name], current[name], exact=exact))
    return findings


def schema_file_findings(release: Capture, schema_root: Path) -> list[str]:
    """Each released schema file that is missing or no longer has its release bytes."""
    exports = dict(cast(Mapping[str, str], _table(release, "catalog")["default_exports"]))
    if "extensions" in release:
        exports.update(cast(Mapping[str, str], _table(release, "extensions")["exports"]))
    findings = []
    for relative, expected in sorted(exports.items()):
        path = schema_root / relative
        if not path.is_file():
            findings.append(f"schemas/{relative}: released schema file is missing")
        elif digest(path.read_bytes()) != expected:
            findings.append(f"schemas/{relative}: bytes differ from the release")
    return findings


def _table(value: object, key: str) -> Mapping[str, object]:
    return cast(Mapping[str, Mapping[str, object]], value)[key]


def _differences(place: str, release: object, current: object, *, exact: bool) -> Iterator[str]:
    if isinstance(release, Mapping) and isinstance(current, Mapping):
        for key, value in release.items():
            if key not in current:
                yield f"{place}.{key}: removed"
            else:
                yield from _differences(f"{place}.{key}", value, current[key], exact=exact)
        if exact:
            yield from (f"{place}.{key}: added" for key in current.keys() - release.keys())
    elif release != current:
        yield f"{place}: {_short(release)} -> {_short(current)}"


def _short(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def _surface(release: Mapping[str, object], current: Mapping[str, object]) -> Iterator[str]:
    for module, names in release.items():
        if module not in current:
            yield f"{module}: module removed"
            continue
        present = cast(Mapping[str, Mapping[str, object]], current[module])
        for name, old in cast(Mapping[str, Mapping[str, object]], names).items():
            place = f"{module}.{name}"
            if name not in present:
                yield f"{place}: removed"
            else:
                yield from _member(place, old, present[name])


def _member(place: str, old: Mapping[str, object], new: Mapping[str, object]) -> Iterator[str]:
    if old["kind"] != new["kind"]:
        yield f"{place}: {old['kind']} became {new['kind']}"
        return
    if "parameters" in old:
        yield from _signature(place, old["parameters"], new.get("parameters"))
    yield from _kept(place, "member", old.get("members", []), new.get("members", []))
    yield from _kept(place, "literal value", old.get("literal", []), new.get("literal", []))
    values = cast(Mapping[str, object], old.get("values", {}))
    now = cast(Mapping[str, object], new.get("values", {}))
    for name, value in values.items():
        if name in now and now[name] != value:
            yield f"{place}.{name}: enum value {value!r} became {now[name]!r}"
    yield from _kept(place, "enum member", list(values), list(now))
    if "value" in old and not _compatible_constant(place, old["value"], new.get("value")):
        yield f"{place}: {_short(old['value'])} -> {_short(new.get('value'))}"


def _compatible_constant(place: str, old: object, new: object) -> bool:
    # The surface encodes only ContractFamily type markers. The extensions section
    # independently checks each released schema ID, binding, version and export digest.
    if (
        place == "kn_ontology.contracts.catalog.EXTENSION_FAMILIES"
        and isinstance(old, list)
        and isinstance(new, list)
    ):
        marker = {"type": "kn_ontology.contracts.catalog.ContractFamily"}
        return new[: len(old)] == old and all(value == marker for value in new[len(old) :])
    return old == new


def _kept(place: str, what: str, old: object, new: object) -> Iterator[str]:
    missing = [item for item in cast(list[object], old) if item not in cast(list[object], new)]
    yield from (f"{place}: {what} {item!r} removed" for item in missing)


def _signature(place: str, old: object, new: object) -> Iterator[str]:
    if old is None:
        return
    if new is None:
        yield f"{place}: call signature is no longer inspectable"
        return
    before = [_parameter(item) for item in cast(list[str], old)]
    after = {name: (kind, default) for kind, name, default in map(_parameter, cast(list[str], new))}
    for kind, name, default in before:
        if name not in after:
            yield f"{place}: parameter {name!r} removed"
        else:
            yield from _kept_parameter(f"{place}: parameter {name!r}", kind, default, after[name])
    yield from _added_parameters(place, {name for _, name, _ in before}, after)
    old_order = [name for kind, name, _ in before if kind in POSITIONAL]
    new_order = [name for name, (kind, _) in after.items() if kind in POSITIONAL]
    if new_order[: len(old_order)] != old_order:
        yield f"{place}: positional parameters reordered: {old_order} -> {new_order}"


def _kept_parameter(place: str, kind: str, default: bool, now: tuple[str, bool]) -> Iterator[str]:
    now_kind, now_default = now
    if now_kind not in (kind, WIDENED) or (kind in VARIADIC and now_kind != kind):
        yield f"{place} changed from {kind} to {now_kind}"
    if default and not now_default:
        yield f"{place} lost its default"


def _added_parameters(
    place: str, released: set[str], after: Mapping[str, tuple[str, bool]]
) -> Iterator[str]:
    for name, (kind, default) in after.items():
        if name not in released and not default and kind not in VARIADIC:
            yield f"{place}: required parameter {name!r} added"


def _parameter(encoded: str) -> tuple[str, str, bool]:
    kind, name = encoded.split(":", 1)
    return kind, name.removesuffix("="), name.endswith("=")
