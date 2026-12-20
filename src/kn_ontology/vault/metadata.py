"""Shared names and Markdown primitives for the Obsidian profiles."""

import json
import re
from collections.abc import Iterable
from enum import StrEnum
from pathlib import PurePosixPath

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import Concept
from kn_ontology.port import VaultConventions
from kn_ontology.vault.notes import CONCEPTS_DIRNAME, note_names

NATIVE_HUB = "taxonomy/native/index.md"
MAPPING_REVIEW = "review/ontology/taxonomy-mappings.md"
TAG_DICTIONARY = "tow/tag-dictionary.json"
TURTLE_PATH = "ontology/book.ttl"
CLASS_DIR = "ontology/classes"
ENTITY_DIR = "ontology/entities"
PROPERTY_DIR = "ontology/properties"
CONCEPT_TAG = "bocr/kind/concept"
CONCEPT_CLASS = f"{CLASS_DIR}/Concept.md"
VOCABULARY = "ontology/index.md"
LINK = re.compile(r"\[\[([^|#\[\]]+)(#\^[A-Za-z][A-Za-z0-9-]*)?\]\]")
_NON_ASCII = re.compile(r"[^\x00-\x7f]")
MAPPED_KEYS = {
    "exactMatch": "mapped_exact",
    "closeMatch": "mapped_close",
    "broadMatch": "mapped_broad",
    "narrowMatch": "mapped_narrow",
    "relatedMatch": "mapped_related",
}
RELATION_KEYS = (
    "broader",
    "narrower",
    "related",
    "part_of",
    "has_part",
    "index_heading",
    "index_subentry",
)
ONTOMARK_LINKS = ("subclass-of", "instance-of", "domain", "range")
ONTOLOGY_IRI = "urn:book-ocr:ontology:"
# Source citation properties: one source on a note, and every source on a cross-source note.
CITATION = "citation"
EXTENDED_NAME = "extended_name"
CITATIONS = "citations"
_SENTENCE_ENDS = (".", "?", "!")


class OntologyProfile(StrEnum):
    CORE = "core"
    TAG_ONTOLOGY = "tag-ontology"
    OPEN_ONTOLOGIES = "open-ontologies"
    ONTOMARK = "ontomark"


type Properties = dict[str, str | list[str]]


def concept_paths(concepts: list[Concept], vault: VaultConventions) -> dict[str, str]:
    names = note_names(concepts, vault)
    return {cid: f"{CONCEPTS_DIRNAME}/{name}.md" for cid, name in names.items()}


def wiki(path: str, anchor: str = "") -> str:
    name = PurePosixPath(path).with_suffix("").as_posix()
    fragment = f"#^{anchor}" if anchor else ""
    return f"[[{name}{fragment}]]"


def evidence_links(rows: list[EvidenceSpan]) -> list[str]:
    return list(dict.fromkeys(wiki(note.file, note.anchor) for row in rows if (note := row.note)))


def front_matter(props: Properties) -> str:
    """Flat YAML with quoted scalars, preserving even non-BMP characters in ASCII."""
    rows = [
        f"{key}: {_NON_ASCII.sub(_yaml_escape, json.dumps(value, ensure_ascii=False))}"
        for key, value in props.items()
    ]
    return "\n".join(["---", *rows, "---", ""])


def extended_name(title: str, citation: str) -> str:
    """`<title>. In: <citation>`, the form of a reading note without a page range."""
    label = " ".join(title.split())
    return f"{label if label.endswith(_SENTENCE_ENDS) else label + '.'} In: {citation}"


def cited(props: Properties, title: str, citation: str | None) -> Properties:
    """The properties with the source citation and extended name after ``book``.

    Without a citation they are returned unchanged, so a view renders as before.
    """
    if citation is None:
        return props
    rows = list(props.items())
    at = list(props).index("book") + 1 if "book" in props else len(rows)
    added: list[tuple[str, str | list[str]]] = [
        (CITATION, citation),
        (EXTENDED_NAME, extended_name(title, citation)),
    ]
    return dict(rows[:at] + added + rows[at:])


def ascii_markdown(text: str) -> str:
    return text.encode("ascii", errors="xmlcharrefreplace").decode("ascii")


def _yaml_escape(match: re.Match[str]) -> str:
    point = ord(match.group())
    return f"\\u{point:04x}" if point <= 0xFFFF else f"\\U{point:08x}"


def key_iri(key: str) -> str:
    """The IRI of a keyed concept or entity: the namespace and the key's text form."""
    return ONTOLOGY_IRI + key


def source_iri(source_sha256: str) -> str:
    """The prefix of a source's scheme, class and property IRIs."""
    return f"{ONTOLOGY_IRI}{source_sha256}:"


def case_collisions(paths: Iterable[str]) -> list[str]:
    """Paths that equal another only by case, which one case-insensitive filesystem merges."""
    seen: dict[str, list[str]] = {}
    for path in paths:
        seen.setdefault(path.casefold(), []).append(path)
    return sorted(path for group in seen.values() if len(group) > 1 for path in group)
