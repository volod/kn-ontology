"""Validate a Tag Ontology dictionary independently of its projection."""

import json
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import cast

from kn_ontology.vault.metadata import TAG_DICTIONARY

_TAG = re.compile(r"[a-z0-9-]+(?:/[a-z0-9-]+)*")


def dictionary_tags(root: Path) -> set[str]:
    try:
        raw: object = json.loads(
            (root / TAG_DICTIONARY).read_bytes(), object_pairs_hook=_unique_object
        )
    except (OSError, ValueError) as exc:
        raise ValueError("Tag Ontology dictionary is missing or is invalid JSON") from exc
    if not isinstance(raw, dict) or not raw:
        raise ValueError("Tag Ontology dictionary must be a non-empty object")
    entries = cast(dict[str, object], raw)
    parents = {tag: _parents(tag, value, entries) for tag, value in entries.items()}
    try:
        TopologicalSorter(parents).prepare()
    except CycleError as exc:
        raise ValueError("Tag Ontology broader links contain a cycle") from exc
    return set(entries)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate dictionary key")
    return result


def _parents(tag: str, raw: object, entries: dict[str, object]) -> list[str]:
    if not _TAG.fullmatch(tag) or not isinstance(raw, dict):
        raise ValueError("invalid Tag Ontology tag or entry")
    description = raw.get("description")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("each Tag Ontology entry needs a description")
    if "facet" in raw and not isinstance(raw["facet"], str):
        raise ValueError("invalid Tag Ontology facet")
    _strings(raw.get("aliases", []))
    parents = _strings(raw.get("broader"))
    for target in [*parents, *_strings(raw.get("related", []))]:
        if target not in entries or target == tag:
            raise ValueError("Tag Ontology relation has an absent target or a self-link")
    return parents


def _strings(raw: object) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ValueError("expected a Tag Ontology list of strings")
    return cast(list[str], raw)
