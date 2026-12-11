"""Check that each profile note names the source citation the producer supplied, and no other.

A note with properties carries `citation` and `extended_name` exactly when the vault's producer
supplied a citation. The other property checks compare notes without these two, so a citation
problem is reported once, here.
"""

from collections.abc import Mapping
from pathlib import PurePosixPath

from rdflib import DCTERMS, Graph, URIRef

from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.vault.metadata import (
    CITATION,
    CLASS_DIR,
    ENTITY_DIR,
    EXTENDED_NAME,
    PROPERTY_DIR,
    TURTLE_PATH,
    VOCABULARY,
    Properties,
    extended_name,
)
from kn_ontology.vault.notes import (
    CANDIDATES_NOTE,
    CANDIDATES_TITLE,
    PROPOSALS_NOTE,
    PROPOSALS_TITLE,
    display,
)
from kn_ontology.vault.profiles import VOCABULARY_TITLE
from kn_ontology.vault.tags import CYCLE_REVIEW, CYCLE_TITLE
from kn_ontology.vault.validate.metadata import parse_properties
from kn_ontology.vault.validate.types import PROFILE_CHECK, Finding

CITATION_KEYS = (CITATION, EXTENDED_NAME)
_FIXED_TITLES = {
    PROPOSALS_NOTE: PROPOSALS_TITLE,
    CANDIDATES_NOTE: CANDIDATES_TITLE,
    CYCLE_REVIEW: CYCLE_TITLE,
    VOCABULARY: VOCABULARY_TITLE,
}


def without_citation(props: Properties) -> Properties:
    return {key: value for key, value in props.items() if key not in CITATION_KEYS}


def expected_names(
    citation: str | None,
    record: BookOntology,
    concepts: Mapping[str, str],
    taxonomy_notes: Mapping[str, str],
) -> dict[str, str]:
    """The extended name each known note carries, by path; empty without a citation.

    ``taxonomy_notes`` are the expected taxonomy notes, rendered with the citation.
    """
    if citation is None:
        return {}
    names = {path: extended_name(title, citation) for path, title in _FIXED_TITLES.items()}
    for concept in record.concepts:
        names[concepts[concept.concept_id]] = extended_name(display(concept), citation)
    for path, text in taxonomy_notes.items():
        name = parse_properties(text).get(EXTENDED_NAME)
        if isinstance(name, str):
            names[path] = name
    return names


def citation_findings(
    citation: str | None, notes: Mapping[str, Properties], names: Mapping[str, str]
) -> list[Finding]:
    """One finding for each checked note whose citation or extended name is wrong."""
    findings: list[Finding] = []
    for path, props in sorted(notes.items()):
        detail = _problem(citation, props, names.get(path) or _derived_name(path, props, citation))
        if detail is not None:
            findings.append(Finding(PROFILE_CHECK, path, detail))
    return findings


def turtle_findings(rdf: Graph, scheme: URIRef, citation: str | None) -> list[Finding]:
    """The native scheme names exactly the supplied citation, or none without one."""
    found = {str(value) for value in rdf.objects(scheme, DCTERMS.bibliographicCitation)}
    if found == ({citation} if citation is not None else set()):
        return []
    return [Finding(PROFILE_CHECK, TURTLE_PATH, "SKOS scheme citation differs from the source")]


def _problem(citation: str | None, props: Properties, name: str | None) -> str | None:
    if citation is None:
        if any(key in props for key in CITATION_KEYS):
            return "source citation on a vault whose producer supplied none"
        return None
    if CITATION not in props:
        return "missing source citation"
    if props[CITATION] != citation:
        return "source citation differs"
    actual = props.get(EXTENDED_NAME)
    if name is None:
        # A note the validator cannot title still names this citation as its source.
        matches = isinstance(actual, str) and actual.endswith(f" In: {citation}")
    else:
        matches = actual == name
    return None if matches else "extended name differs from the note title and citation"


def _derived_name(path: str, props: Properties, citation: str | None) -> str | None:
    """The extended name of a typed note: a class or property by its name, an entity by label."""
    if citation is None:
        return None
    if path.startswith((f"{CLASS_DIR}/", f"{PROPERTY_DIR}/")):
        return extended_name(PurePosixPath(path).stem, citation)
    labels = props.get("aliases")
    if path.startswith(f"{ENTITY_DIR}/") and isinstance(labels, list) and len(labels) == 1:
        return extended_name(labels[0], citation)
    return None
