"""Checksum-pinned synthetic reference scheme files."""

import hashlib
import json
from pathlib import Path

from kn_ontology.contracts.vocabulary import KN_SEMANTIC_NAMESPACE, VerificationState

_FIXTURE_ROOT = "urn:kn-ontology:testing:"
_TURTLE = f"""\
@prefix ex: <{_FIXTURE_ROOT}> .
@prefix kn: <{KN_SEMANTIC_NAMESPACE}> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

ex:scheme a skos:ConceptScheme ;
    kn:verificationState "verified" ;
    skos:hasTopConcept ex:sensor .

ex:sensor a skos:Concept ; skos:prefLabel "Sensor"@en .
ex:probe a skos:Concept ; skos:inScheme ex:scheme ;
    skos:prefLabel "Pulse probe"@en ; skos:altLabel "Pulse detector"@en ;
    skos:broader ex:sensor .
"""


def scheme_manifest(
    path: Path, scheme_id: str, *, verification: VerificationState | None = None
) -> Path:
    """Write a manifest pinning the supplied synthetic Turtle or CSV file."""
    data = {
        "file": path.name,
        "scheme_id": scheme_id,
        "publisher": "Fixture publisher",
        "edition": "Test edition",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    if verification is not None:
        data["verification"] = verification
    destination = path.with_suffix(".yaml")
    destination.write_text(json.dumps(data), encoding="ascii")
    return destination


def planted_reference_scheme(folder: Path) -> Path:
    """Write the planted SKOS fixture and return its manifest path."""
    path = folder / "reference.ttl"
    path.write_text(_TURTLE, encoding="ascii")
    return scheme_manifest(path, _FIXTURE_ROOT + "scheme")
