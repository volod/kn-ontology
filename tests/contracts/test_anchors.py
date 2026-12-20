"""Evidence references and anchors are an opt-in family whose schema accepts resolved evidence."""

import json
from pathlib import Path
from typing import Any, get_args

import pytest
from jsonschema.validators import validator_for
from pydantic import ValidationError

from kn_ontology.contracts.anchors import (
    CODE_STATUS,
    EVIDENCE_ANCHORS_SCHEMA_ID,
    AnchorCode,
    AnchorDiagnostic,
    EvidenceAnchor,
    EvidenceAnchors,
    MediaSelector,
    TextSelector,
)
from kn_ontology.contracts.catalog import (
    EXTENSION_FAMILIES,
    FAMILIES,
    json_schema,
    published_families,
    schema_exports,
)
from kn_ontology.devtools import anchor_resolution
from tests.keys.fixtures import example

REFERENCE_ID = example("ref")


@pytest.fixture(scope="module")
def record(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out: Path = tmp_path_factory.mktemp("anchors")
    anchor_resolution.report(out)
    loaded: dict[str, Any] = json.loads((out / anchor_resolution.CURRENT_NAME).read_bytes())
    return loaded


def _family() -> Any:
    return next(row for row in EXTENSION_FAMILIES if row.schema_id == EVIDENCE_ANCHORS_SCHEMA_ID)


def test_the_anchor_record_is_an_opt_in_extension_family() -> None:
    family = _family()
    assert family not in FAMILIES and family in published_families()
    path = f"{EVIDENCE_ANCHORS_SCHEMA_ID}/{family.version}.schema.json"
    assert path not in schema_exports() and path in schema_exports(published_families())


def test_the_exported_schema_accepts_resolved_evidence_of_every_kind(
    record: dict[str, Any],
) -> None:
    schema = json_schema(_family())
    validator_for(schema)(schema).validate(record)
    kinds = {row["evidence"]["kind"] for row in record["anchors"]}
    assert kinds == {"text", "media", "record"}
    assert (
        EvidenceAnchors.model_validate(record).anchors[0].reference_id
        == (record["anchors"][0]["reference_id"])
    )


def test_every_diagnostic_code_has_exactly_one_status() -> None:
    assert set(CODE_STATUS) == set(get_args(AnchorCode))
    assert set(CODE_STATUS.values()) == {"invalid", "stale", "unresolved", "inaccessible"}
    with pytest.raises(ValidationError, match="has status stale"):
        AnchorDiagnostic(
            reference_id=REFERENCE_ID, status="invalid", code="superseded-revision", detail="x"
        )


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda row: row["anchors"].reverse(), "sorted order"),
        (lambda row: row["anchors"].append(row["anchors"][0]), "sorted order"),
        (lambda row: row["anchors"][0].update(reference_id=REFERENCE_ID), "does not match"),
        (lambda row: row["anchors"][0]["reference"].update(artifact="x.md"), "does not match"),
    ],
)
def test_inconsistent_anchor_records_are_refused(
    record: dict[str, Any], edit: Any, message: str
) -> None:
    edited = json.loads(json.dumps(record))
    edit(edited)
    with pytest.raises(ValidationError, match=message):
        EvidenceAnchors.model_validate(edited)


def test_anchor_evidence_must_match_the_selector_kind(record: dict[str, Any]) -> None:
    first = dict(record["anchors"][0])
    first["evidence"] = {"kind": "record", "key": "k", "field": None, "value": 1}
    with pytest.raises(ValidationError, match="differs from its selector kind"):
        EvidenceAnchor.model_validate(first)


@pytest.mark.parametrize(
    ("model", "payload", "message"),
    [
        (TextSelector, {"kind": "text", "char_start": 4, "char_end": 4}, "span is empty"),
        (
            MediaSelector,
            {
                "kind": "media",
                "stream": "a",
                "timebase": {"numerator": 1, "denominator": 1000},
                "start": 9,
                "end": 3,
            },
            "interval is empty",
        ),
        (
            MediaSelector,
            {
                "kind": "media",
                "stream": "a",
                "timebase": {"numerator": 0, "denominator": 1000},
                "start": 0,
                "end": 3,
            },
            "greater than or equal to 1",
        ),
    ],
)
def test_empty_spans_intervals_and_timebases_are_refused(
    model: Any, payload: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        model.model_validate(payload)
