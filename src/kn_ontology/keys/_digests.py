"""Key patterns for record schemas, and the digests that are never content keys.

A version digest detects a change of content; an integrity digest proves bytes. A name digest is
the frozen naming codec of label-derived vault notes: a positional locator, never an identity.
"""

import hashlib
import json
import re

from kn_ontology.contracts.key_registry import Registry

from ._codec import KeyErrorDetail

DIGEST_PATTERN = r"^[0-9a-f]{64}$"


def key_pattern(registry: Registry, *labels: str) -> str:
    """One JSON Schema alternative per accepted kind: label, kind code, version and variant."""
    codes = {kind.label: kind.code for kind in registry.kinds}
    if not codes.keys() >= set(labels):
        raise KeyErrorDetail("registry.unknown_kind")
    alternatives = [
        f"{re.escape(label)}-{codes[label]:03x}[0-9a-f]{{9}}8[0-9a-f]{{3}}[89ab][0-9a-f]{{15}}"
        for label in labels
    ]
    return "^(?:" + "|".join(alternatives) + ")$"


def version_digest(value: object) -> str:
    """The SHA-256 of a JSON value's compact, key-sorted, ASCII encoding."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def text_digest(text: str) -> str:
    """The integrity digest of text: the SHA-256 of its UTF-8 bytes."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def name_digest(*parts: str) -> str:
    """The digest part of a label-derived note name, unchanged since release 1.0.0."""
    return hashlib.sha256(json.dumps(parts).encode("ascii")).hexdigest()
