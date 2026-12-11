from dataclasses import replace
from pathlib import Path

import pytest
from rdflib import DCTERMS, Graph, URIRef

from kn_ontology.port import source_citation
from kn_ontology.vault.metadata import (
    CITATION,
    EXTENDED_NAME,
    ONTOLOGY_IRI,
    TURTLE_PATH,
    OntologyProfile,
    cited,
    extended_name,
)
from kn_ontology.vault.notes import CONCEPTS_HUB
from kn_ontology.vault.validate.citation import citation_findings
from kn_ontology.vault.validate.metadata import parse_properties
from kn_ontology.vault.validate.profiles import ontology_findings
from kn_ontology.vault.validate.types import RenderedVault
from tests.vault.planted import ProfileFixture, render_vault

# Non-ASCII, a colon, an ampersand, and a closing period, as an author-date citation has them.
CITATION_TEXT = "M\u00fcller, A. (2020). Pulse probes: Theory & practice. Example Press."
_MISSING = "missing source citation"
_DIFFERS = "source citation differs"
_UNDECLARED = "source citation on a vault whose producer supplied none"
_NAME = "extended name differs from the note title and citation"


@pytest.fixture(params=list(OntologyProfile))
def pair(tmp_path: Path, request: pytest.FixtureRequest) -> tuple[ProfileFixture, ProfileFixture]:
    plain = render_vault(tmp_path / "plain", request.param)
    return plain, render_vault(tmp_path / "cited", request.param, CITATION_TEXT)


def _details(vault: RenderedVault, fixture: ProfileFixture) -> set[tuple[str, str]]:
    return {
        (row.file, row.detail)
        for row in ontology_findings(vault, fixture.anchors, fixture.conventions)
    }


def test_citation_names_every_note_and_changes_nothing_else(
    pair: tuple[ProfileFixture, ProfileFixture],
) -> None:
    plain, cited_vault = pair
    assert plain.files.keys() == cited_vault.files.keys()
    with_props = 0
    for path, payload in plain.files.items():
        before, after = payload.decode("utf-8"), cited_vault.files[path].decode("utf-8")
        if path == TURTLE_PATH or not before.startswith("---\n"):
            assert path in {TURTLE_PATH, CONCEPTS_HUB} or before == after
            continue
        with_props += 1
        old, new = parse_properties(before), parse_properties(after)
        assert new[CITATION] == CITATION_TEXT, path
        name = new[EXTENDED_NAME]
        assert isinstance(name, str) and name.endswith(f". In: {CITATION_TEXT}"), path
        assert {key: value for key, value in new.items() if key not in old} == {
            CITATION: CITATION_TEXT,
            EXTENDED_NAME: name,
        }
        assert list(new)[list(new).index("book") + 1] == CITATION
        assert before.split("\n---\n", 1)[1] == after.split("\n---\n", 1)[1]
    assert with_props >= 8
    assert plain.files[CONCEPTS_HUB] == cited_vault.files[CONCEPTS_HUB]
    sensor = parse_properties(cited_vault.files[cited_vault.sensor_path].decode("utf-8"))
    assert sensor[EXTENDED_NAME] == f"Sensor. In: {CITATION_TEXT}"
    assert "\\u00fc" in cited_vault.files[cited_vault.sensor_path].decode("ascii")
    assert not _details(plain.vault, plain)
    assert not _details(cited_vault.vault, cited_vault)


def test_validation_reports_a_changed_missing_and_undeclared_citation(
    pair: tuple[ProfileFixture, ProfileFixture],
) -> None:
    plain, cited_vault = pair
    sensor = cited_vault.sensor_path
    changed = replace(cited_vault.vault, citation="Other, B. (2021). Another book.")
    assert (sensor, _DIFFERS) in _details(changed, cited_vault)
    missing = replace(plain.vault, citation=CITATION_TEXT)
    assert (plain.sensor_path, _MISSING) in _details(missing, plain)
    undeclared = replace(cited_vault.vault, citation=None)
    found = _details(undeclared, cited_vault)
    assert (sensor, _UNDECLARED) in found
    # A citation problem is reported once, not again as a property difference.
    assert {detail for _, detail in found} <= {
        _UNDECLARED,
        "SKOS scheme citation differs from the source",
    }
    notes = {doc.rel: doc for doc in cited_vault.vault.docs}
    doc = notes[sensor]
    renamed = doc.text.replace(f'{EXTENDED_NAME}: "Sensor. In:', f'{EXTENDED_NAME}: "Probe. In:')
    assert renamed != doc.text
    notes[sensor] = replace(doc, text=renamed)
    damaged = replace(cited_vault.vault, docs=list(notes.values()))
    assert _details(damaged, cited_vault) == {(sensor, _NAME)}


def test_skos_scheme_names_the_citation(tmp_path: Path) -> None:
    plain = render_vault(tmp_path / "plain", OntologyProfile.OPEN_ONTOLOGIES)
    fixture = render_vault(tmp_path / "cited", OntologyProfile.OPEN_ONTOLOGIES, CITATION_TEXT)
    before, after = (
        plain.files[TURTLE_PATH].decode("ascii"),
        fixture.files[TURTLE_PATH].decode("ascii"),
    )
    assert "dcterms" not in before
    added = set(after.splitlines()) - set(before.splitlines())
    assert added == {
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        next(line for line in after.splitlines() if "bibliographicCitation" in line),
    }
    rdf = Graph().parse(data=after, format="turtle")
    scheme = URIRef(f"{ONTOLOGY_IRI}{fixture.vault.source_sha256}:native")
    assert [str(value) for value in rdf.objects(scheme, DCTERMS.bibliographicCitation)] == [
        CITATION_TEXT
    ]
    stale = replace(fixture.vault, root=plain.vault.root)
    found = ontology_findings(stale, fixture.anchors, fixture.conventions)
    assert any(row.file == TURTLE_PATH and "citation" in row.detail for row in found)


@pytest.mark.parametrize(
    "text", ["", "  ", " Lead", "Trail ", "Two\nlines", "Two\rlines", "A\u2028B"]
)
def test_a_citation_is_one_non_empty_line(text: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="one non-empty line"):
        source_citation(text)
    with pytest.raises(ValueError, match="one non-empty line"):
        RenderedVault(tmp_path, "core", "manifest.json", "0" * 64, "Pulse", [], text)


def test_extended_name_follows_the_reading_note_form() -> None:
    assert extended_name("Sensor", "C.") == "Sensor. In: C."
    assert extended_name("Why  probes?", "C.") == "Why probes? In: C."
    assert extended_name("Ends here.", "C.") == "Ends here. In: C."
    props = {"bocr_kind": "concept", "book": "Pulse", "tags": ["x"]}
    assert cited(props, "Sensor", None) is props
    assert list(cited(props, "Sensor", "C.")) == [
        "bocr_kind",
        "book",
        CITATION,
        EXTENDED_NAME,
        "tags",
    ]
    assert list(cited({"kind": "x"}, "T", "C.")) == ["kind", CITATION, EXTENDED_NAME]


def test_a_note_without_a_known_title_still_names_the_citation() -> None:
    named = {CITATION: "C.", EXTENDED_NAME: "Anything. In: C."}
    stray = "concepts/stray.md"
    assert citation_findings("C.", {stray: named}, {}) == []
    wrong = named | {EXTENDED_NAME: "Anything. In: D."}
    assert [row.detail for row in citation_findings("C.", {stray: wrong}, {})] == [_NAME]
    entity = "ontology/entities/x.md"
    assert citation_findings("C.", {entity: named | {"aliases": ["A", "B"]}}, {}) == []
    assert citation_findings(None, {stray: {"book": "Pulse"}}, {}) == []
