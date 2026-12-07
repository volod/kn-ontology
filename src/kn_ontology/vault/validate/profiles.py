"""Check displayed ontology profiles against their published source records."""

import re
from collections.abc import Mapping
from pathlib import Path

import yaml
from rdflib import RDF, SKOS, Graph, URIRef
from rdflib.exceptions import ParserError

from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings
from kn_ontology.layout import MAPPINGS_RELATIVE, ONTOLOGY_RELATIVE
from kn_ontology.port import VaultConventions
from kn_ontology.vault.metadata import (
    CLASS_DIR,
    CONCEPT_CLASS,
    ENTITY_DIR,
    LINK,
    MAPPING_REVIEW,
    ONTOLOGY_IRI,
    PROPERTY_DIR,
    TAG_DICTIONARY,
    TURTLE_PATH,
    VOCABULARY,
    OntologyProfile,
    Properties,
    concept_paths,
)
from kn_ontology.vault.notes import CANDIDATES_NOTE, PROPOSALS_NOTE
from kn_ontology.vault.profiles import concept_metadata, concept_relations, mapped_links
from kn_ontology.vault.tags import CYCLE_REVIEW, tag_ontology
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.metadata import (
    parse_properties,
    property_links,
    read_properties,
    valid_typed_note,
)
from kn_ontology.vault.validate.tags import dictionary_tags
from kn_ontology.vault.validate.types import Finding, RenderedVault, VaultNote

_ONTOLOGY = ONTOLOGY_RELATIVE
_CHECK = "ontology-profile"
_INLINE = re.compile(rf"(?m)^([A-Za-z][A-Za-z0-9_-]*)::\s+({LINK.pattern})$")
_NOTE_DIRS = ("concepts/", "taxonomy/", f"{CLASS_DIR}/", f"{ENTITY_DIR}/", f"{PROPERTY_DIR}/")


def ontology_findings(
    vault: RenderedVault, anchors: dict[Path, set[str]], conventions: VaultConventions
) -> list[Finding]:
    """Every way the displayed profile disagrees with the vault's ontology records."""
    raw = vault.profile
    if raw is None:
        return []
    try:
        profile = OntologyProfile(raw if isinstance(raw, str) else "")
    except ValueError:
        return [Finding(_CHECK, vault.manifest, "missing or unknown ontology profile")]
    findings: list[Finding] = []
    records = _records(vault, conventions, findings)
    if records is None:
        return findings
    record, taxonomy = records
    docs = {doc.rel: doc for doc in vault.docs}
    tags = _assets(vault.root, profile, record, taxonomy, findings)
    _concepts(vault.book, profile, record, taxonomy, tags, docs, findings)
    expected = taxonomy.notes(vault.book, tags)
    _note_findings(profile, record.source_sha256, expected, docs, anchors, findings)
    return findings


def _records(
    vault: RenderedVault, conventions: VaultConventions, findings: list[Finding]
) -> tuple[BookOntology, VaultTaxonomy] | None:
    source = vault.source_sha256
    book_dir = vault.root
    try:
        record = BookOntology.model_validate_json((book_dir / _ONTOLOGY).read_bytes())
        if record.source_sha256 != source:
            raise ValueError("different source")
    except (OSError, ValueError):
        findings.append(Finding(_CHECK, _ONTOLOGY, "missing or invalid source ontology"))
        return None
    paths = concept_paths(record.concepts, conventions)
    path = book_dir / MAPPINGS_RELATIVE
    alignment = None
    if path.exists():
        try:
            alignment = BookTaxonomyMappings.model_validate_json(path.read_bytes())
            if alignment.source_sha256 != source or any(
                row.concept_id not in paths for row in alignment.mappings
            ):
                raise ValueError("different source or concepts")
        except (OSError, ValueError):
            findings.append(Finding(_CHECK, MAPPINGS_RELATIVE, "invalid taxonomy mappings"))
            return None
    return record, VaultTaxonomy(alignment, paths, conventions)


def _assets(
    root: Path,
    profile: OntologyProfile,
    record: BookOntology,
    taxonomy: VaultTaxonomy,
    findings: list[Finding],
) -> dict[str, list[str]]:
    tags: dict[str, list[str]] = {}
    if profile == OntologyProfile.TAG_ONTOLOGY:
        tags, _, _ = tag_ontology(record, taxonomy)
        try:
            used = {tag for values in tags.values() for tag in values}
            if not used <= dictionary_tags(root):
                raise ValueError("profile tags are missing from the dictionary")
        except ValueError as exc:
            findings.append(Finding(_CHECK, TAG_DICTIONARY, str(exc)))
    elif (root / TAG_DICTIONARY).exists():
        findings.append(Finding(_CHECK, TAG_DICTIONARY, "dictionary is for tag-ontology"))
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        _check_turtle(root, record, findings)
    elif (root / TURTLE_PATH).exists():
        findings.append(Finding(_CHECK, TURTLE_PATH, "Turtle file is for open-ontologies"))
    return tags


def _check_turtle(root: Path, record: BookOntology, findings: list[Finding]) -> None:
    try:
        rdf = Graph().parse(
            data=(root / TURTLE_PATH).read_bytes(),
            format="turtle",
            publicID="https://book-ocr.invalid/vault/",
        )
    except (OSError, ParserError, SyntaxError, ValueError):
        findings.append(Finding(_CHECK, TURTLE_PATH, "missing or invalid SKOS Turtle"))
        return
    scheme = URIRef(f"{ONTOLOGY_IRI}{record.source_sha256}:native")
    if (scheme, RDF.type, SKOS.ConceptScheme) not in rdf:
        findings.append(Finding(_CHECK, TURTLE_PATH, "missing native SKOS scheme"))
    for concept in record.concepts:
        term = URIRef(f"{ONTOLOGY_IRI}{record.source_sha256}:{concept.concept_id}")
        labels = {str(value) for value in rdf.objects(term, SKOS.prefLabel)}
        aliases = {str(value) for value in rdf.objects(term, SKOS.altLabel)}
        if labels != {concept.label} or aliases != {alias.label for alias in concept.aliases}:
            findings.append(Finding(_CHECK, TURTLE_PATH, "SKOS labels differ from source ontology"))
            break


def _concepts(
    book: str,
    profile: OntologyProfile,
    record: BookOntology,
    taxonomy: VaultTaxonomy,
    tags: dict[str, list[str]],
    docs: Mapping[str, VaultNote],
    findings: list[Finding],
) -> None:
    relations = concept_relations(record.relationships, taxonomy.concepts)
    iri = f"{ONTOLOGY_IRI}{record.source_sha256}:"
    for concept in record.concepts:
        cid = concept.concept_id
        path = taxonomy.concepts[cid]
        props, fields = concept_metadata(
            concept,
            profile,
            book,
            relations[cid],
            mapped_links(taxonomy, cid),
            tags.get(path, []),
            iri,
        )
        doc = docs.get(path)
        if doc is None:
            findings.append(Finding(_CHECK, path, "missing concept note"))
            continue
        actual = _properties(doc, findings)
        if actual is not None and props != actual:
            findings.append(Finding(_CHECK, path, "concept properties or evidence differ"))
        expected = sorted((key, value) for key, values in fields.items() for value in values)
        actual_fields = sorted((match[1], match[2]) for match in _INLINE.finditer(doc.body))
        if expected != actual_fields:
            findings.append(Finding(_CHECK, path, "inline relation fields differ"))


def _properties(doc: VaultNote, findings: list[Finding]) -> Properties | None:
    try:
        return read_properties(doc)
    except (OSError, ValueError, yaml.YAMLError):
        findings.append(Finding(_CHECK, doc.rel, "invalid flat YAML or unquoted link values"))
        return None


def _note_findings(
    profile: OntologyProfile,
    sha256: str,
    expected: dict[str, str],
    docs: Mapping[str, VaultNote],
    anchors: dict[Path, set[str]],
    findings: list[Finding],
) -> None:
    typed = profile in {OntologyProfile.OPEN_ONTOLOGIES, OntologyProfile.ONTOMARK}
    required = set(expected)
    if typed:
        required.update((CONCEPT_CLASS, VOCABULARY))
    if profile == OntologyProfile.ONTOMARK:
        required.update(f"{PROPERTY_DIR}/{name}.md" for name in ("related", "part-of"))
    for path in sorted(required - docs.keys()):
        findings.append(Finding(_CHECK, path, "missing profile note"))
    for path, doc in docs.items():
        if path.startswith(_NOTE_DIRS) or path in required | {
            PROPOSALS_NOTE,
            CANDIDATES_NOTE,
            CYCLE_REVIEW,
        }:
            _check_note(doc, profile, sha256, expected.get(path), docs, anchors, findings)


def _check_note(
    doc: VaultNote,
    profile: OntologyProfile,
    sha256: str,
    expected: str | None,
    docs: Mapping[str, VaultNote],
    anchors: dict[Path, set[str]],
    findings: list[Finding],
) -> None:
    props = _properties(doc, findings)
    if props is None:
        return
    path = doc.rel
    if not property_links(props, docs, anchors):
        findings.append(Finding(_CHECK, path, "front matter link or block anchor is missing"))
    if (path.startswith("taxonomy/") or path == MAPPING_REVIEW) and (
        expected is None or parse_properties(expected) != props
    ):
        findings.append(Finding(_CHECK, path, "taxonomy note properties differ"))
    typed_paths = (CLASS_DIR, ENTITY_DIR, PROPERTY_DIR)
    if not path.startswith(tuple(f"{folder}/" for folder in typed_paths)):
        return
    if not valid_typed_note(path, profile, sha256, props, docs):
        findings.append(Finding(_CHECK, path, "invalid class, individual, or property metadata"))
