"""Parse the generated flat YAML and resolve its quoted wikilinks."""

from collections.abc import Mapping
from pathlib import Path
from typing import cast

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

from kn_ontology.vault.metadata import (
    CLASS_DIR,
    ENTITY_DIR,
    LINK,
    ONTOMARK_LINKS,
    OntologyProfile,
    Properties,
    key_iri,
    source_iri,
)
from kn_ontology.vault.validate.types import VaultNote

_STRING = "tag:yaml.org,2002:str"
_SEQUENCE = "tag:yaml.org,2002:seq"


def read_properties(doc: VaultNote) -> Properties:
    """Keep duplicate, nested, and unquoted link values visible to the validator."""
    return parse_properties(doc.path.read_text(encoding="utf-8") if doc.text is None else doc.text)


def parse_properties(text: str) -> Properties:
    start, end = "---\n", "\n---\n"
    if not text.startswith(start) or end not in text[len(start) :]:
        raise ValueError("missing YAML front matter")
    node = yaml.compose(text[len(start) :].split(end, 1)[0], Loader=yaml.SafeLoader)
    if not isinstance(node, MappingNode) or node.tag != "tag:yaml.org,2002:map":
        raise ValueError("expected a flat YAML mapping")
    props: Properties = {}
    for key, value in node.value:
        name = _string(key)
        if name in props:
            raise ValueError("duplicate YAML property")
        if isinstance(value, SequenceNode) and value.tag == _SEQUENCE:
            props[name] = [_string(item) for item in value.value]
        else:
            props[name] = _string(value)
    return props


def _string(node: yaml.Node) -> str:
    if not isinstance(node, ScalarNode) or node.tag != _STRING:
        raise ValueError("expected a string or list of quoted strings")
    if LINK.fullmatch(node.value) and node.style not in {'"', "'"}:
        raise ValueError("wikilinks must be quoted")
    return cast(str, node.value)


def property_links(
    props: Properties, docs: Mapping[str, VaultNote], anchors: dict[Path, set[str]]
) -> bool:
    """Resolve links used as values, including front matter's block anchors."""
    for key, raw in props.items():
        if key in {"aliases", "book", "scheme", "reference_id", "publisher", "edition"}:
            continue
        values = [raw] if isinstance(raw, str) else raw
        if not all(_resolves(value, docs, anchors) for value in values):
            return False
    return True


def _resolves(value: str, docs: Mapping[str, VaultNote], anchors: dict[Path, set[str]]) -> bool:
    link = LINK.fullmatch(value)
    if link is None:
        return not value.startswith("[[")
    target = docs.get(link[1] + ".md")
    if target is None:
        return False
    return link[2] is None or link[2][2:] in anchors.get(target.path.resolve(), set())


def valid_typed_note(
    path: str,
    profile: OntologyProfile,
    sha256: str,
    props: Properties,
    docs: Mapping[str, VaultNote],
) -> bool:
    entity = path.startswith(f"{ENTITY_DIR}/")
    if entity and not props.get("evidence"):
        return False
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        return (
            _class_link(props.get("type"), docs)
            if entity
            else path.startswith(f"{CLASS_DIR}/") and props.get("bocr_kind") == "ontology_class"
        )
    if profile != OntologyProfile.ONTOMARK:
        return False
    kind = "individual" if entity else "class" if path.startswith(f"{CLASS_DIR}/") else "property"
    return _ontomark_type(kind, sha256, props, docs)


def _ontomark_type(
    kind: str,
    sha256: str,
    props: Properties,
    docs: Mapping[str, VaultNote],
) -> bool:
    iri = props.get("iri")
    if props.get("type") != kind or not isinstance(iri, str):
        return False
    if kind == "individual":
        entity = props.get("bocr_entity_id")
        if not isinstance(entity, str) or iri != key_iri(entity):
            return False
    elif not iri.startswith(source_iri(sha256)):
        return False
    if kind == "individual" and not props.get("instance-of"):
        return False
    for field in ONTOMARK_LINKS:
        value = props.get(field, [])
        if not isinstance(value, list) or not all(_class_link(link, docs) for link in value):
            return False
    return True


def _class_link(raw: str | list[str] | None, docs: Mapping[str, VaultNote]) -> bool:
    if not isinstance(raw, str):
        return False
    link = LINK.fullmatch(raw)
    return (
        link is not None
        and link[2] is None
        and link[1].startswith(f"{CLASS_DIR}/")
        and link[1] + ".md" in docs
    )
