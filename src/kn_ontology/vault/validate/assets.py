"""Check the files a profile adds beside its notes: the tag dictionary and the SKOS Turtle."""

from pathlib import Path

from rdflib import RDF, SKOS, Graph, URIRef
from rdflib.exceptions import ParserError

from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.vault.metadata import ONTOLOGY_IRI, TAG_DICTIONARY, TURTLE_PATH, OntologyProfile
from kn_ontology.vault.tags import tag_ontology
from kn_ontology.vault.taxonomy import VaultTaxonomy
from kn_ontology.vault.validate.citation import turtle_findings
from kn_ontology.vault.validate.tags import dictionary_tags
from kn_ontology.vault.validate.types import PROFILE_CHECK, Finding, RenderedVault


def asset_findings(
    vault: RenderedVault,
    profile: OntologyProfile,
    record: BookOntology,
    taxonomy: VaultTaxonomy,
    findings: list[Finding],
) -> dict[str, list[str]]:
    """Check the profile's tag dictionary or Turtle and return the tags its notes carry."""
    root = vault.root
    tags: dict[str, list[str]] = {}
    if profile == OntologyProfile.TAG_ONTOLOGY:
        tags, _, _ = tag_ontology(record, taxonomy)
        try:
            used = {tag for values in tags.values() for tag in values}
            if not used <= dictionary_tags(root):
                raise ValueError("profile tags are missing from the dictionary")
        except ValueError as exc:
            findings.append(Finding(PROFILE_CHECK, TAG_DICTIONARY, str(exc)))
    elif (root / TAG_DICTIONARY).exists():
        findings.append(Finding(PROFILE_CHECK, TAG_DICTIONARY, "dictionary is for tag-ontology"))
    if profile == OntologyProfile.OPEN_ONTOLOGIES:
        _check_turtle(root, record, vault.citation, findings)
    elif (root / TURTLE_PATH).exists():
        findings.append(Finding(PROFILE_CHECK, TURTLE_PATH, "Turtle file is for open-ontologies"))
    return tags


def _check_turtle(
    root: Path, record: BookOntology, citation: str | None, findings: list[Finding]
) -> None:
    try:
        rdf = Graph().parse(
            data=(root / TURTLE_PATH).read_bytes(),
            format="turtle",
            publicID="https://book-ocr.invalid/vault/",
        )
    except (OSError, ParserError, SyntaxError, ValueError):
        findings.append(Finding(PROFILE_CHECK, TURTLE_PATH, "missing or invalid SKOS Turtle"))
        return
    scheme = URIRef(f"{ONTOLOGY_IRI}{record.source_sha256}:native")
    if (scheme, RDF.type, SKOS.ConceptScheme) not in rdf:
        findings.append(Finding(PROFILE_CHECK, TURTLE_PATH, "missing native SKOS scheme"))
    findings.extend(turtle_findings(rdf, scheme, citation))
    for concept in record.concepts:
        term = URIRef(f"{ONTOLOGY_IRI}{record.source_sha256}:{concept.concept_id}")
        labels = {str(value) for value in rdf.objects(term, SKOS.prefLabel)}
        aliases = {str(value) for value in rdf.objects(term, SKOS.altLabel)}
        if labels != {concept.label} or aliases != {alias.label for alias in concept.aliases}:
            findings.append(
                Finding(PROFILE_CHECK, TURTLE_PATH, "SKOS labels differ from source ontology")
            )
            break
