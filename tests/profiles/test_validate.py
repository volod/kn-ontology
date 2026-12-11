"""One validator admits or refuses the inputs of both planted profiles with a distinct code."""

from typing import Any

import pytest
from pydantic import BaseModel

from kn_ontology.devtools.profile_statements import build, outcome_rows
from kn_ontology.profiles.build import build_statement_set, statement_set_bytes
from kn_ontology.profiles.validate import ProfileValidator
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.profiles import PROBE_CONCEPT, SCHEME_ID
from kn_ontology.testing.session_statements import THERMAL
from kn_ontology.testing.statements import PlantedInputs, producer_object

REFUSED_CODES = {
    "datatype",
    "missing-qualifier",
    "object-type",
    "profile-mismatch",
    "qualifier-value",
    "subject-type",
    "undeclared-qualifier",
    "unit",
    "unknown-object",
    "unknown-property",
    "value-not-allowed",
    "malformed",
}


def test_both_profiles_meet_every_planted_expectation(
    session: PlantedInputs, observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    for planted in (session, observations):
        rows = outcome_rows(planted, build(planted, schemes))
        assert [row for row in rows if not row["matches"]] == []
    expected = {*session.expected.values(), *observations.expected.values()}
    assert expected >= REFUSED_CODES


def test_refused_inputs_stay_out_of_the_record(
    observations: PlantedInputs, schemes: list[Scheme]
) -> None:
    result = build(observations, schemes)
    admitted = {row.statement.statement_id for row in result.record.statements}
    refused = {row.target_id for row in result.diagnostics if row.status == "refused"}
    assert admitted.isdisjoint(refused)
    assert all(row.detail for row in result.diagnostics)


def test_json_payloads_validate_as_their_typed_records(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    typed = build(session, schemes)
    as_json = build_statement_set(
        session.profile,
        [_json(row) for row in session.objects],
        [_json(row) for row in session.statements.values()],
        identities=[_json(row) for row in session.identities.values()],
        decisions=session.decisions,
        schemes=schemes,
    )
    assert statement_set_bytes(as_json.record) == statement_set_bytes(typed.record)
    assert as_json.diagnostics == typed.diagnostics


def test_repeated_inputs_collapse_and_differing_objects_are_refused(
    session: PlantedInputs,
) -> None:
    validator = ProfileValidator(session.profile)
    first = producer_object("ramble:idea/twin", "idea", "Twin")
    other = producer_object("ramble:idea/twin", "idea", "Twin idea")
    assert list(validator.objects([first, first]).rows) == ["ramble:idea/twin"]
    refused = validator.objects([first, other])
    assert refused.rows == {}
    assert [row.code for row in refused.diagnostics] == ["conflicting-object"]


def test_object_mappings_must_name_a_pinned_scheme_and_a_known_concept(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    validator = ProfileValidator(session.profile, schemes)
    unpinned = producer_object(
        THERMAL, "component", "T", [], [("other", "x", "exactMatch", "accepted")]
    )
    unknown = producer_object(
        THERMAL, "component", "T", [], [(SCHEME_ID, "nope", "closeMatch", "proposed")]
    )
    known = producer_object(
        THERMAL, "component", "T", [], [(SCHEME_ID, PROBE_CONCEPT, "closeMatch", "proposed")]
    )
    assert validator.objects([unpinned]).diagnostics[0].code == "unknown-scheme"
    assert validator.objects([unknown]).diagnostics[0].code == "unknown-concept"
    assert list(validator.objects([known]).rows) == [THERMAL]
    # Without loaded schemes the validator checks only that the scheme is pinned.
    assert list(ProfileValidator(session.profile).objects([unknown]).rows) == [THERMAL]


def test_a_supplied_scheme_must_match_the_pinned_one(
    session: PlantedInputs, schemes: list[Scheme]
) -> None:
    changed = Scheme(
        schemes[0].metadata.model_copy(update={"edition": "Other edition"}), schemes[0].concepts
    )
    with pytest.raises(ValueError, match="does not match the pinned"):
        ProfileValidator(session.profile, [changed])
    with pytest.raises(ValueError, match="unknown concept"):
        ProfileValidator(session.profile, [Scheme(schemes[0].metadata, {})])


def _json(row: Any) -> Any:
    return row.model_dump(mode="json") if isinstance(row, BaseModel) else row
