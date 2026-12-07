from pathlib import Path

import pytest

from kn_ontology.contracts.vocabulary import SKOS_VERIFICATION_PREDICATE
from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
from kn_ontology.testing import scheme_manifest

_HEADER = "id,pref_label,alt_labels,broader\n"
_SCHEME = "<urn:test:scheme> a skos:ConceptScheme .\n"
_PREFIXES = "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"


@pytest.mark.parametrize(
    ("contents", "error"),
    [
        ("id,label\n", "CSV header"),
        (_HEADER + "a,Alpha\n", "four columns"),
        (_HEADER + "a,Alpha,,\na,Another,,\n", "duplicate taxonomy concept"),
        (_HEADER + "a,Alpha,,b\n", "invalid broader IDs"),
        (_HEADER + 'a,"unfinished\n', "invalid taxonomy CSV"),
        (_HEADER, "no active labelled concepts"),
    ],
)
def test_rejects_malformed_pinned_csv(tmp_path: Path, contents: str, error: str) -> None:
    path = tmp_path / "scheme.csv"
    path.write_text(contents, encoding="ascii")
    with pytest.raises(ValueError, match=error):
        load_scheme(read_scheme_input(scheme_manifest(path, "scheme")), tmp_path)


@pytest.mark.parametrize(
    ("scheme_id", "contents", "error"),
    [
        ("local", _SCHEME, "absolute scheme IRI"),
        ("urn:test:unknown", _SCHEME, "ConceptScheme not found"),
        ("urn:test:scheme", "<unfinished", "invalid SKOS Turtle"),
        (
            "urn:test:scheme",
            _SCHEME + "<urn:test:a> a skos:Concept ; skos:topConceptOf <urn:test:scheme> .",
            "no preferred label",
        ),
        (
            "urn:test:scheme",
            _SCHEME + f"<urn:test:scheme> <{SKOS_VERIFICATION_PREDICATE}> "
            '"verified", "unverified" .',
            "conflicting SKOS verification",
        ),
        (
            "urn:test:scheme",
            _SCHEME + f'<urn:test:scheme> <{SKOS_VERIFICATION_PREDICATE}> "unknown" .',
            "unknown SKOS verification",
        ),
    ],
)
def test_rejects_malformed_pinned_turtle(
    tmp_path: Path, scheme_id: str, contents: str, error: str
) -> None:
    path = tmp_path / "scheme.ttl"
    path.write_text(_PREFIXES + contents, encoding="ascii")
    with pytest.raises(ValueError, match=error):
        load_scheme(read_scheme_input(scheme_manifest(path, scheme_id)), tmp_path)


@pytest.mark.parametrize("contents", ["[", "publisher: Example\n"])
def test_manifest_errors_name_the_input(tmp_path: Path, contents: str) -> None:
    manifest = tmp_path / "scheme.yaml"
    manifest.write_text(contents, encoding="ascii")
    with pytest.raises(ValueError, match=r"invalid taxonomy manifest .*scheme\.yaml"):
        read_scheme_input(manifest)


def test_pinned_format_requires_supported_extension(tmp_path: Path) -> None:
    path = tmp_path / "scheme.txt"
    path.write_text(_HEADER, encoding="ascii")
    with pytest.raises(ValueError, match=r"expected a \.ttl or \.csv"):
        load_scheme(read_scheme_input(scheme_manifest(path, "scheme")), tmp_path)
