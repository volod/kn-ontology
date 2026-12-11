"""Project evidenced taxonomy links into the Tag Ontology dictionary."""

import json
from collections import defaultdict
from graphlib import TopologicalSorter
from pathlib import PurePosixPath
from typing import TypedDict

from kn_ontology.contracts.ontology import BookOntology, Relationship
from kn_ontology.vault.metadata import NATIVE_HUB, evidence_links, wiki
from kn_ontology.vault.taxonomy import VaultTaxonomy

NATIVE_TAG = "bocr/native"
_SCHEME_ROOT = "bocr/taxonomy"
CYCLE_REVIEW = "review/ontology/tag-hierarchy.md"
CYCLE_TITLE = "Cyclic broader links omitted from the tag dictionary"


class TagEntry(TypedDict):
    description: str
    aliases: list[str]
    broader: list[str]
    related: list[str]
    facet: str


def tag_ontology(
    record: BookOntology, taxonomy: VaultTaxonomy
) -> tuple[dict[str, list[str]], bytes, str]:
    """Return note tags, the dictionary, and the review text for cyclic broader links."""
    tags, dictionary, review = _native(record, taxonomy.concepts)
    _schemes(taxonomy, tags, dictionary)
    return tags, (json.dumps(dictionary, indent=2, sort_keys=True) + "\n").encode("ascii"), review


def _native(
    record: BookOntology, paths: dict[str, str]
) -> tuple[dict[str, list[str]], dict[str, TagEntry], str]:
    parents, skipped = _parents(record.relationships)
    names: dict[str, str] = {}
    for cid in TopologicalSorter({cid: parents.get(cid, []) for cid in paths}).static_order():
        parent = names[parents[cid][0]] if parents.get(cid) else NATIVE_TAG
        names[cid] = f"{parent}/{PurePosixPath(paths[cid]).stem}"
    related: dict[str, list[str]] = defaultdict(list)
    for row in record.relationships:
        if row.kind == "related":
            related[row.subject].append(names[row.object])
            related[row.object].append(names[row.subject])

    dictionary = {NATIVE_TAG: _entry("Native taxonomy", [], "native")}
    tags = {NATIVE_HUB: [NATIVE_TAG]}
    for concept in record.concepts:
        cid = concept.concept_id
        tag = names[cid]
        tags[paths[cid]] = [tag]
        dictionary[tag] = _entry(
            concept.definition or concept.label,
            [names[parent] for parent in parents.get(cid, [])] or [NATIVE_TAG],
            "native",
            aliases=[alias.label for alias in concept.aliases],
            related=sorted(related[cid]),
        )
    review = _cycle_review(skipped, paths) if skipped else ""
    return tags, dictionary, review


def _parents(
    relationships: list[Relationship],
) -> tuple[dict[str, list[str]], list[Relationship]]:
    parents: dict[str, list[str]] = defaultdict(list)
    skipped: list[Relationship] = []
    for row in relationships:
        if row.kind == "broader":
            if _reachable(row.object, row.subject, parents):
                skipped.append(row)
            else:
                parents[row.subject].append(row.object)
    return parents, skipped


def _reachable(start: str, stop: str, parents: dict[str, list[str]]) -> bool:
    pending, seen = [start], set()
    while pending:
        node = pending.pop()
        if node == stop:
            return True
        if node not in seen:
            seen.add(node)
            pending.extend(parents.get(node, []))
    return False


def _cycle_review(skipped: list[Relationship], paths: dict[str, str]) -> str:
    rows = [f"# {CYCLE_TITLE}", ""]
    for row in skipped:
        evidence = ", ".join(evidence_links(row.evidence))
        rows.append(f"- {wiki(paths[row.subject])} -> {wiki(paths[row.object])} -- {evidence}")
    return "\n".join(rows) + "\n"


def _schemes(
    taxonomy: VaultTaxonomy, tags: dict[str, list[str]], dictionary: dict[str, TagEntry]
) -> None:
    if taxonomy.alignment is None or not taxonomy.schemes:
        return
    dictionary[_SCHEME_ROOT] = _entry("Reference taxonomies", [], "taxonomy")
    scheme_tags: dict[str, str] = {}
    for scheme in taxonomy.alignment.schemes:
        path = taxonomy.schemes[scheme.scheme_id]
        tag = f"{_SCHEME_ROOT}/{PurePosixPath(path).parent.name}"
        scheme_tags[scheme.scheme_id] = tag
        tags[path] = [tag]
        dictionary[tag] = _entry(scheme.publisher, [_SCHEME_ROOT], "taxonomy")
    for cid, rows in taxonomy.accepted.items():
        for row in rows:
            path = taxonomy.references[row.scheme_id, row.reference_id]
            parent = scheme_tags[row.scheme_id]
            tag = f"{parent}/{PurePosixPath(path).stem}"
            dictionary.setdefault(tag, _entry(row.reference_label, [parent], "taxonomy"))
            tags[path] = [tag]
            if tag not in tags[taxonomy.concepts[cid]]:
                tags[taxonomy.concepts[cid]].append(tag)


def _entry(
    description: str,
    broader: list[str],
    facet: str,
    *,
    aliases: list[str] | None = None,
    related: list[str] | None = None,
) -> TagEntry:
    return {
        "description": description,
        "broader": broader,
        "facet": facet,
        "aliases": aliases or [],
        "related": related or [],
    }
