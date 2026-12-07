"""A producer can cite a document alone or attach either known locator."""

import pytest
from jsonschema.validators import validator_for

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.testing import markdown_document

_CORE = {"doc_id": "terms", "char_start": 0, "char_end": 5, "role": "term", "method": "glossary"}
_PAGE = {"kind": "page", "page": 1, "block_id": "paragraph-3"}
_NOTE = {"kind": "note", "file": "notes.md", "anchor": "gauge"}


@pytest.mark.parametrize("locators", [[], [_PAGE], [_NOTE], [_PAGE, _NOTE]])
def test_evidence_accepts_each_supported_locator_combination(
    locators: list[dict[str, object]],
) -> None:
    payload = {**_CORE, "locators": locators}
    schema = EvidenceSpan.model_json_schema()
    validator_for(schema)(schema).validate(payload)
    assert EvidenceSpan.model_validate(payload).model_dump() == payload


def test_a_fragment_can_cite_evidence_without_a_locator() -> None:
    doc = markdown_document("terms", "Gauge", "glossary")
    assert doc.resolved(0, 5, "term", "glossary") == [EvidenceSpan.model_validate(_CORE)]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"locators": [{"kind": "url", "url": "https://example.test/"}]}, "union_tag_invalid"),
        ({"locators": [{"kind": "page", "page": 1}]}, "block_id"),
        ({"locators": [{**_NOTE, "printed": "3"}]}, "extra_forbidden"),
        ({"locators": [_PAGE, _PAGE]}, "distinct kinds"),
        ({"char_end": 0}, "span is empty"),
        ({"doc_id": ""}, "doc_id"),
    ],
)
def test_invalid_evidence_is_refused(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        EvidenceSpan.model_validate({**_CORE, **changes})
