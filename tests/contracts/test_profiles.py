"""Profile and statement records are opt-in families whose schemas accept the planted run."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema.validators import validator_for
from pydantic import ValidationError

from kn_ontology.contracts.catalog import (
    EXTENSION_FAMILIES,
    FAMILIES,
    json_schema,
    published_families,
    schema_exports,
)
from kn_ontology.contracts.profile_diagnostics import ProfileDiagnostic
from kn_ontology.contracts.profiles import (
    DOMAIN_PROFILE_SCHEMA_ID,
    DomainProfile,
    LiteralRange,
    Unit,
)
from kn_ontology.contracts.statement_set import (
    STATEMENTS_SCHEMA_ID,
    ConflictFinding,
    StatementSet,
    conflict_id,
    make_decision,
    make_identity,
)
from kn_ontology.contracts.statements import StatementBody, TimeInterval, instant
from kn_ontology.devtools import profile_statements
from kn_ontology.keys._records import OTHER_STATEMENT, STATEMENT
from kn_ontology.testing.profiles import observation_profile

ST_A, ST_B = sorted((STATEMENT, OTHER_STATEMENT))


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out: Path = tmp_path_factory.mktemp("profiles")
    assert profile_statements.report(out)["passed"]
    return out


def _family(schema_id: str) -> Any:
    return next(row for row in EXTENSION_FAMILIES if row.schema_id == schema_id)


def _load(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_bytes())
    return loaded


def test_profile_and_statement_records_are_opt_in_extension_families() -> None:
    for schema_id in (DOMAIN_PROFILE_SCHEMA_ID, STATEMENTS_SCHEMA_ID):
        family = _family(schema_id)
        assert family not in FAMILIES and family in published_families()
        path = f"{schema_id}/{family.version}.schema.json"
        assert path not in schema_exports() and path in schema_exports(published_families())


@pytest.mark.parametrize("namespace", ["session-notes", "field-ops"])
def test_the_exported_schemas_accept_the_planted_records(run: Path, namespace: str) -> None:
    for schema_id, name, model in (
        (DOMAIN_PROFILE_SCHEMA_ID, profile_statements.PROFILE_NAME, DomainProfile),
        (STATEMENTS_SCHEMA_ID, profile_statements.STATEMENTS_NAME, StatementSet),
    ):
        record = _load(run / namespace / name)
        schema = json_schema(_family(schema_id))
        validator_for(schema)(schema).validate(record)
        assert model.model_validate(record).model_dump(mode="json") == record


def test_a_profile_refuses_undeclared_names_and_cycles() -> None:
    payload = observation_profile().model_dump(mode="json")
    broken = json.loads(json.dumps(payload))
    broken["properties"][0]["subject_types"] = ["vehicle"]
    with pytest.raises(ValidationError, match="undeclared subject type"):
        DomainProfile.model_validate(broken)
    cyclic = json.loads(json.dumps(payload))
    cyclic["object_types"][1]["broader"] = ["machine"]
    with pytest.raises(ValidationError, match="its own broader type"):
        DomainProfile.model_validate(cyclic)
    facet = json.loads(json.dumps(payload))
    facet["facets"] = ["weather"]
    with pytest.raises(ValidationError, match="undeclared facet"):
        DomainProfile.model_validate(facet)
    required = json.loads(json.dumps(payload))
    required["properties"][0]["required_qualifiers"] = ["weather"]
    with pytest.raises(ValidationError, match="requires a qualifier it does not allow"):
        DomainProfile.model_validate(required)


def test_literal_ranges_declare_units_and_allowed_values_consistently() -> None:
    with pytest.raises(ValidationError, match="declares units"):
        LiteralRange(kind="literal", datatype="quantity")
    with pytest.raises(ValidationError, match="base unit"):
        LiteralRange(
            kind="literal", datatype="quantity", units=[Unit(symbol="min", denominator=60)]
        )
    with pytest.raises(ValidationError, match="only a string range"):
        LiteralRange(kind="literal", datatype="integer", allowed=["1"])


def test_statement_rows_refuse_inconsistent_content(run: Path) -> None:
    record = _load(run / "field-ops" / profile_statements.STATEMENTS_NAME)
    statement = record["statements"][0]["statement"]
    tampered = {**statement, "property": "completed"}
    with pytest.raises(ValidationError, match="statement ID does not match"):
        StatementSet.model_validate(
            {**record, "statements": [{**record["statements"][0], "statement": tampered}]}
        )
    body = {key: value for key, value in statement.items() if key != "statement_id"}
    unsorted = [{"name": "status", "value": "planned"}, {"name": "scenario", "value": "base"}]
    with pytest.raises(ValidationError, match="sorted order"):
        StatementBody.model_validate({**body, "qualifiers": unsorted})
    with pytest.raises(ValidationError, match="no UTC offset"):
        StatementBody.model_validate({**body, "recorded_at": "2026-04-01T08:00:00"})
    orphan = {**record, "objects": record["objects"][1:]}
    with pytest.raises(ValidationError, match="outside its set"):
        StatementSet.model_validate(orphan)


def test_intervals_decisions_identities_and_conflicts_check_themselves() -> None:
    with pytest.raises(ValidationError, match="end after it starts"):
        TimeInterval(start="2026-04-02", end="2026-04-01")
    with pytest.raises(ValidationError, match="at least one bound"):
        TimeInterval()
    assert instant("2026-04-01") == instant("2026-04-01T02:00:00+02:00")
    with pytest.raises(ValidationError, match="names its replacement"):
        make_decision(ST_A, "superseded", reviewer="r", reason="x", decided_at="2026-04-01")
    with pytest.raises(ValidationError, match="supersede itself"):
        make_decision(
            ST_A,
            "superseded",
            reviewer="r",
            reason="x",
            decided_at="2026-04-01",
            superseded_by=ST_A,
        )
    decision = make_decision(ST_A, "accepted", reviewer="r", reason="x", decided_at="2026-04-01")
    with pytest.raises(ValidationError, match="decision ID"):
        type(decision).model_validate({**decision.model_dump(), "reason": "other"})
    identity = make_identity("Ana", ["ramble:person/b", "ramble:person/a"])
    assert identity.members == ["ramble:person/a", "ramble:person/b"]
    with pytest.raises(ValidationError, match="identity ID"):
        type(identity).model_validate({**identity.model_dump(), "label": "Other"})
    pair = [ST_A, ST_B]
    found = ConflictFinding(
        conflict_id=conflict_id(pair), property="hours", subject="x:y", statements=pair
    )
    assert found.statements == pair
    with pytest.raises(ValidationError, match="sorted order"):
        ConflictFinding(
            conflict_id=conflict_id(pair), property="hours", subject="x:y", statements=pair[::-1]
        )
    with pytest.raises(ValidationError, match="has status lead"):
        ProfileDiagnostic(target_id="x", status="refused", code="shared-label", detail="d")
