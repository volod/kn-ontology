from dataclasses import replace
from pathlib import Path

import pytest

from kn_ontology.vault.metadata import (
    ENTITY_DIR,
    MAPPING_REVIEW,
    TAG_DICTIONARY,
    TURTLE_PATH,
    OntologyProfile,
)
from kn_ontology.vault.tags import CYCLE_REVIEW
from kn_ontology.vault.validate.metadata import parse_properties
from kn_ontology.vault.validate.profiles import ontology_findings
from tests.vault.planted import ProfileFixture, render_vault, write_files


@pytest.fixture(params=list(OntologyProfile))
def rendered_vault(tmp_path: Path, request: pytest.FixtureRequest) -> ProfileFixture:
    return render_vault(tmp_path, request.param)


def test_planted_profile_projects_reviewed_links_and_reports_missing_anchors(
    rendered_vault: ProfileFixture,
) -> None:
    fixture = rendered_vault
    vault = fixture.vault
    docs = {doc.rel: doc for doc in vault.docs}
    assert not ontology_findings(vault, fixture.anchors, fixture.conventions)
    sensor = docs[fixture.sensor_path]
    assert "exactMatch Sensor" in sensor.body
    review = docs[MAPPING_REVIEW].text
    assert "proposed exactMatch" in review and "accepted exactMatch" in review
    assert fixture.reference_link in review
    if vault.profile == OntologyProfile.TAG_ONTOLOGY:
        assert "Cyclic broader links" in docs[CYCLE_REVIEW].body
        assert fixture.reference_link not in sensor.body
        assert len(parse_properties(sensor.text)["tags"]) == 2
    elif vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        assert f"exactMatch:: {fixture.reference_link}" in sensor.body
    else:
        assert parse_properties(sensor.text)["mapped_exact"] == [fixture.reference_link]

    findings = ontology_findings(vault, {}, fixture.conventions)
    assert any("block anchor" in row.detail and row.file == fixture.sensor_path for row in findings)


def test_profile_validation_detects_damaged_view_and_assets(rendered_vault: ProfileFixture) -> None:
    fixture = rendered_vault
    vault = fixture.vault
    notes = {doc.rel: doc for doc in vault.docs}
    notes[MAPPING_REVIEW] = replace(notes[MAPPING_REVIEW], text="---\nbook: Pulse\n---\n")
    sensor = notes[fixture.sensor_path]
    notes[fixture.sensor_path] = replace(
        sensor, text=sensor.text.replace('book: "Pulse"', 'book: "Other"')
    )
    if vault.profile in {OntologyProfile.OPEN_ONTOLOGIES, OntologyProfile.ONTOMARK}:
        entity = next(doc for doc in notes.values() if doc.rel.startswith(f"{ENTITY_DIR}/"))
        notes[entity.rel] = replace(entity, text=entity.text.replace("evidence:", "other:"))
    if vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        notes[fixture.sensor_path] = replace(notes[fixture.sensor_path], body="No inline fields")
        (vault.root / TURTLE_PATH).write_text("", encoding="ascii")
    elif vault.profile == OntologyProfile.TAG_ONTOLOGY:
        (vault.root / TAG_DICTIONARY).write_text(
            '{"unused":{"description":"Unused","broader":[]}}', encoding="ascii"
        )
    else:
        write_files(vault.root, {TAG_DICTIONARY: b"{}", TURTLE_PATH: b""})
    damaged = replace(vault, docs=list(notes.values()))
    findings = ontology_findings(damaged, fixture.anchors, fixture.conventions)
    details = {row.detail for row in findings}
    assert {"concept properties or evidence differ", "taxonomy note properties differ"} <= details
    if vault.profile == OntologyProfile.OPEN_ONTOLOGIES:
        assert {
            "invalid class, individual, or property metadata",
            "inline relation fields differ",
            "missing native SKOS scheme",
            "SKOS labels differ from source ontology",
        } <= details
    elif vault.profile == OntologyProfile.TAG_ONTOLOGY:
        assert "profile tags are missing from the dictionary" in details
    else:
        assert {"dictionary is for tag-ontology", "Turtle file is for open-ontologies"} <= details
