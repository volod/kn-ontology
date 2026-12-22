"""Extend the source ontology notes with one Obsidian metadata profile."""

from collections import defaultdict
from pathlib import PurePosixPath

from kn_ontology.contracts.graph import EntityNode
from kn_ontology.contracts.ontology import BookOntology, Concept, Relationship
from kn_ontology.port import source_citation
from kn_ontology.vault.metadata import (
    CLASS_DIR,
    CONCEPT_CLASS,
    CONCEPT_TAG,
    ENTITY_DIR,
    MAPPED_KEYS,
    NATIVE_HUB,
    PROPERTY_DIR,
    RELATION_KEYS,
    TAG_DICTIONARY,
    VOCABULARY,
    OntologyProfile,
    Properties,
    ascii_markdown,
    case_collisions,
    cited,
    evidence_links,
    front_matter,
    key_iri,
    source_iri,
    wiki,
)
from kn_ontology.vault.notes import (
    CANDIDATES_NOTE,
    CANDIDATES_TITLE,
    CONCEPTS_HUB,
    PROPOSALS_NOTE,
    PROPOSALS_TITLE,
    display,
    note_text,
)
from kn_ontology.vault.tags import CYCLE_REVIEW, CYCLE_TITLE, tag_ontology
from kn_ontology.vault.taxonomy import VaultTaxonomy

_RELATIONS = {
    "broader": ("broader", "narrower"),
    "part-of": ("part_of", "has_part"),
    "related": ("related", "related"),
    "index-subentry": ("index_heading", "index_subentry"),
}
VOCABULARY_TITLE = "Ontology vocabulary"
_REVIEW_NOTES = (
    (PROPOSALS_NOTE, "ontology_review", PROPOSALS_TITLE),
    (CANDIDATES_NOTE, "term_review", CANDIDATES_TITLE),
)
_INLINE_KEYS = {
    "part_of": "partOf",
    "has_part": "hasPart",
    "index_heading": "indexHeading",
    "index_subentry": "indexSubentry",
}


def apply_profile(
    profile: OntologyProfile,
    notes: dict[str, str],
    record: BookOntology,
    taxonomy: VaultTaxonomy,
    book: str,
    entities: list[EntityNode],
    *,
    citation: str | None = None,
) -> dict[str, bytes]:
    """Rewrite ``notes`` in the profile and return its assets.

    With a source ``citation``, every note that has properties names it and its extended name;
    the concepts hub, a navigation note without properties, keeps none.
    """
    citation = source_citation(citation)
    assets: dict[str, bytes] = {}
    tags: dict[str, list[str]] = {}
    if profile == OntologyProfile.TAG_ONTOLOGY:
        tags, assets[TAG_DICTIONARY], cycle_review = tag_ontology(record, taxonomy)
        if cycle_review:
            props: Properties = {"bocr_kind": "tag_hierarchy_review", "book": book}
            notes[CYCLE_REVIEW] = front_matter(cited(props, CYCLE_TITLE, citation)) + cycle_review
    iri = source_iri(record.source_sha256)
    _concept_notes(notes, record, taxonomy, profile, book, tags, iri, citation)
    for path, kind, title in _REVIEW_NOTES:
        if path in notes:
            props = cited({"bocr_kind": kind, "book": book}, title, citation)
            notes[path] = front_matter(props) + ascii_markdown(notes[path])
    notes.update(taxonomy.notes(book, tags, citation=citation))
    if CONCEPTS_HUB not in notes:
        notes[CONCEPTS_HUB] = f"[Contents]({taxonomy.vault.home_note})\n\n# Concepts\n"
    notes[CONCEPTS_HUB] = (
        ascii_markdown(notes[CONCEPTS_HUB]) + f"\n[Taxonomy schemes]({NATIVE_HUB})\n"
    )
    if CYCLE_REVIEW in notes:
        notes[CONCEPTS_HUB] += f"\n[Tag hierarchy review]({CYCLE_REVIEW})\n"
    if profile in {OntologyProfile.OPEN_ONTOLOGIES, OntologyProfile.ONTOMARK}:
        notes.update(_typed_notes(profile, entities, book, iri, citation))
        notes[CONCEPTS_HUB] += f"\n[Ontology vocabulary]({VOCABULARY})\n"
    clashes = case_collisions([*notes, *assets])
    if clashes:
        raise ValueError(f"vault paths differ only by case: {', '.join(clashes)}")
    return assets


def _concept_notes(
    notes: dict[str, str],
    record: BookOntology,
    taxonomy: VaultTaxonomy,
    profile: OntologyProfile,
    book: str,
    tags: dict[str, list[str]],
    iri: str,
    citation: str | None,
) -> None:
    links = concept_relations(record.relationships, taxonomy.concepts)
    for concept in record.concepts:
        cid = concept.concept_id
        path = taxonomy.concepts[cid]
        mapped = mapped_links(taxonomy, cid)
        props, fields = concept_metadata(
            concept, profile, book, links[cid], mapped, tags.get(path, []), iri, citation=citation
        )
        old_body = notes[path].split("\n---\n", 1)[1]
        inline = [f"{key}:: {link}" for key, values in fields.items() for link in values]
        notes[path] = front_matter(props) + ascii_markdown(old_body)
        if inline:
            notes[path] += "\n## Ontology relations\n\n" + "\n\n".join(inline) + "\n"


def concept_relations(
    relationships: list[Relationship], paths: dict[str, str]
) -> dict[str, dict[str, list[str]]]:
    links: dict[str, dict[str, list[str]]] = {
        cid: {key: [] for key in RELATION_KEYS} for cid in paths
    }
    for row in relationships:
        forward, back = _RELATIONS[row.kind]
        links[row.subject][forward].append(wiki(paths[row.object]))
        links[row.object][back].append(wiki(paths[row.subject]))
    return links


def mapped_links(taxonomy: VaultTaxonomy, cid: str) -> dict[str, list[str]]:
    mapped: dict[str, list[str]] = defaultdict(list)
    for row in taxonomy.accepted.get(cid, []):
        mapped[row.kind].append(taxonomy.link(row))
    return mapped


def concept_metadata(
    concept: Concept,
    profile: OntologyProfile,
    book: str,
    links: dict[str, list[str]],
    mapped: dict[str, list[str]],
    tags: list[str],
    iri: str,
    *,
    citation: str | None = None,
) -> tuple[Properties, dict[str, list[str]]]:
    evidence = [
        *concept.evidence,
        *(span for alias in concept.aliases for span in alias.evidence),
        *(locator.evidence for locator in concept.index_locators),
    ]
    props: Properties = {
        "bocr_concept_id": concept.concept_id,
        "book": book,
        "aliases": [alias.label for alias in concept.aliases],
        "evidence": evidence_links(evidence),
    }
    props = cited(props, display(concept), citation)
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        props["type"] = wiki(CONCEPT_CLASS)
        return props, {_INLINE_KEYS.get(key, key): values for key, values in links.items()} | mapped
    if profile == OntologyProfile.TAG_ONTOLOGY:
        props.update({"bocr_kind": "concept", "tags": tags})
        return props, {}
    if profile == OntologyProfile.ONTOMARK:
        props.update(
            {"type": "class", "iri": key_iri(concept.concept_id), "subclass-of": links["broader"]}
        )
    else:
        props.update({"bocr_kind": "concept", "tags": [CONCEPT_TAG]})
    props.update({key: values for key, values in links.items() if values})
    props.update({MAPPED_KEYS[key]: values for key, values in mapped.items()})
    return props, {}


def _typed_notes(
    profile: OntologyProfile, entities: list[EntityNode], book: str, iri: str, citation: str | None
) -> dict[str, str]:
    ontomark = profile == OntologyProfile.ONTOMARK
    classes = {CONCEPT_CLASS, *(_entity_class(node) for node in entities)}
    notes: dict[str, str] = {}
    for path in sorted(classes):
        title = PurePosixPath(path).stem
        props: Properties = {"bocr_kind": "ontology_class", "book": book}
        if ontomark:
            props.update({"type": "class", "iri": f"{iri}class:{title.lower()}"})
        notes[path] = front_matter(cited(props, title, citation)) + f"\n# {title}\n"
    if ontomark:
        for name in ("related", "part-of"):
            props = {
                "bocr_kind": "ontology_property",
                "book": book,
                "type": "property",
                "iri": f"{iri}property:{name}",
            }
            props = cited(props, name, citation)
            notes[f"{PROPERTY_DIR}/{name}.md"] = front_matter(props) + f"\n# {name}\n"
    rows = [f"- {wiki(path)}" for path in notes]
    for entity in sorted(entities, key=lambda row: (row.label.casefold(), row.node_id)):
        path = f"{ENTITY_DIR}/{entity.node_id}.md"
        notes[path] = _entity_note(entity, profile, book, iri, citation)
        rows.append(f"- {note_text(entity.label)} {wiki(path)}")
    props = cited({"bocr_kind": "ontology_vocabulary", "book": book}, VOCABULARY_TITLE, citation)
    notes[VOCABULARY] = front_matter(props)
    notes[VOCABULARY] += ascii_markdown(f"\n# {VOCABULARY_TITLE}\n\n" + "\n".join(rows) + "\n")
    return notes


def _entity_class(node: EntityNode) -> str:
    return f"{CLASS_DIR}/{node.term_type.title()}.md"


def _entity_note(
    node: EntityNode, profile: OntologyProfile, book: str, iri: str, citation: str | None
) -> str:
    cls = wiki(_entity_class(node))
    props: Properties = {
        "bocr_kind": "typed_entity",
        "book": book,
        "bocr_entity_id": node.node_id,
        "aliases": [node.label],
        "evidence": evidence_links(node.evidence),
    }
    props = cited(props, node.label, citation)
    if profile == OntologyProfile.ONTOMARK:
        props.update({"type": "individual", "instance-of": [cls], "iri": key_iri(node.node_id)})
    else:
        props["type"] = cls
    body = f"\n# {note_text(node.label)}\n\n> {note_text(node.definition)}\n\n"
    body += "\n".join(f"- {link}" for link in evidence_links(node.evidence)) + "\n"
    return front_matter(props) + ascii_markdown(body)
