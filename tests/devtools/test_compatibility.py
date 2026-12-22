import copy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from kn_ontology.contracts import catalog
from kn_ontology.contracts.base import ArtifactContract
from kn_ontology.contracts.catalog import (
    EXTENSION_FAMILIES,
    FAMILIES,
    ContractFamily,
    schema_exports,
)
from kn_ontology.devtools.compatibility import outputs
from kn_ontology.devtools.compatibility.check import BASELINE_RELATIVE, load_capture
from kn_ontology.devtools.compatibility.compare import compare, schema_file_findings
from kn_ontology.devtools.contracts import generate
from kn_ontology.devtools.project_root import discover_project_root

ROOT = discover_project_root(Path(__file__).parent)
ASSEMBLE = "kn_ontology.ontology.assemble"
EVIDENCE = "kn_ontology.lexicon.evidence"
ONTOLOGY_SCHEMA = "kn-ontology.ontology/2.0.0.schema.json"


class ExampleRecord(ArtifactContract):
    note: str


EXTENSION = ContractFamily(
    "kn-ontology.example-extension", "An opt-in example record.", ExampleRecord, "0.1.0"
)


@pytest.fixture
def baseline() -> dict[str, Any]:
    return load_capture(ROOT / BASELINE_RELATIVE)


def _edited(baseline: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(baseline)


def test_additions_are_compatible(baseline: dict[str, Any]) -> None:
    current = _edited(baseline)
    surface = current["surface"]
    surface["kn_ontology.snapshots"] = {"build": {"kind": "function", "parameters": []}}
    surface[ASSEMBLE]["assemble_ontology"]["parameters"].append("KEYWORD_ONLY:citation=")
    surface[ASSEMBLE]["extended"] = {"kind": "function", "parameters": []}
    surface[EVIDENCE]["FlagReason"]["literal"].append("citation-changed")
    surface[EVIDENCE]["LexiconFlag"]["members"].append("citation")
    current["outputs"]["pulse"]["digests"]["citations"] = "0" * 64
    assert compare(baseline, current) == []


def test_surface_breaks_are_reported(baseline: dict[str, Any]) -> None:
    current = _edited(baseline)
    surface = current["surface"]
    del surface["kn_ontology.layout"]
    flag = surface[EVIDENCE]["LexiconFlag"]
    flag["members"].remove("confusion")
    flag["parameters"] = [*flag["parameters"], "POSITIONAL_OR_KEYWORD:citation"]
    text = surface[EVIDENCE]["RecognitionText"]
    text["parameters"] = ["POSITIONAL_OR_KEYWORD:confusion", "POSITIONAL_OR_KEYWORD:source"]
    surface[EVIDENCE]["FlagReason"]["literal"].remove("near-miss")
    surface[ASSEMBLE]["assemble_ontology"] = {"kind": "class", "members": []}
    surface["kn_ontology.metadata"]["DISTRIBUTION_NAME"]["value"] = "renamed"
    del surface["kn_ontology.port"]["EvidenceSource"]
    assert sorted(compare(baseline, current)) == sorted(
        [
            f"{ASSEMBLE}.assemble_ontology: function became class",
            f"{EVIDENCE}.FlagReason: literal value 'near-miss' removed",
            f"{EVIDENCE}.LexiconFlag: member 'confusion' removed",
            f"{EVIDENCE}.LexiconFlag: required parameter 'citation' added",
            f"{EVIDENCE}.RecognitionText: parameter 'confusion' lost its default",
            f"{EVIDENCE}.RecognitionText: parameter 'evidence_key' removed",
            f"{EVIDENCE}.RecognitionText: positional parameters reordered: "
            "['source', 'confusion'] -> ['confusion', 'source']",
            "kn_ontology.layout: module removed",
            "kn_ontology.metadata.DISTRIBUTION_NAME: 'kn-ontology' -> 'renamed'",
            "kn_ontology.port.EvidenceSource: removed",
        ]
    )


def test_parameter_kinds_may_only_widen(baseline: dict[str, Any]) -> None:
    current = _edited(baseline)
    text = current["surface"][EVIDENCE]["RecognitionText"]
    text["parameters"] = [
        "KEYWORD_ONLY:source",
        "POSITIONAL_OR_KEYWORD:confusion=",
        "POSITIONAL_OR_KEYWORD:evidence_key=",
    ]
    assert compare(baseline, current) == [
        f"{EVIDENCE}.RecognitionText: parameter 'source' changed from "
        "POSITIONAL_OR_KEYWORD to KEYWORD_ONLY",
        f"{EVIDENCE}.RecognitionText: positional parameters reordered: "
        "['source', 'confusion'] -> ['confusion', 'evidence_key']",
    ]


def test_changed_records_and_outputs_are_reported(baseline: dict[str, Any]) -> None:
    current = _edited(baseline)
    pulse = current["outputs"]["pulse"]
    concept_id, label = next(iter(pulse["concept-ids"].items()))
    del pulse["concept-ids"][concept_id]
    pulse["concept-ids"]["c-0000000000000000"] = label
    locator = next(iter(pulse["evidence-locators"]))
    pulse["evidence-locators"][locator] = "moved.md[0:1] term"
    pulse["vault"]["core"]["concepts/sensor.md"] = "0" * 64
    pulse["findings"]["ontomark"]["intact"].append(["ontology-profile", "x.md", "new finding"])
    del current["outputs"]["corpus"]
    findings = compare(baseline, current)
    assert f"outputs.pulse.concept-ids.{concept_id}: removed" in findings
    assert any(row.startswith(f"outputs.pulse.evidence-locators.{locator}:") for row in findings)
    assert any(row.startswith("outputs.pulse.vault.core.concepts/sensor.md:") for row in findings)
    assert any(row.startswith("outputs.pulse.findings.ontomark.intact:") for row in findings)
    assert "outputs.corpus: removed" in findings
    assert len(findings) == 5


def test_only_sections_the_release_holds_are_compared(baseline: dict[str, Any]) -> None:
    assert compare(baseline, {"identity": {}}) == [
        "surface: missing from the capture",
        "catalog: missing from the capture",
        "extensions: missing from the capture",
        "outputs: missing from the capture",
    ]
    assert compare({"identity": {"version": "2.0.0"}}, {}) == []


def _catalog_with(
    monkeypatch: pytest.MonkeyPatch, families: tuple[ContractFamily, ...]
) -> dict[str, object]:
    """The captured catalog as if `families` were the released default selection."""
    monkeypatch.setattr(outputs, "FAMILIES", families)
    monkeypatch.setattr(outputs, "schema_exports", lambda: schema_exports(families))
    return {"catalog": outputs.catalog()}


def test_a_changed_default_catalog_is_detected(
    baseline: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    released = {"catalog": baseline["catalog"]}
    assert compare(released, _catalog_with(monkeypatch, FAMILIES)) == []

    reordered = compare(released, _catalog_with(monkeypatch, FAMILIES[::-1]))
    assert reordered and all(row.startswith("catalog.families:") for row in reordered)

    widened = compare(released, _catalog_with(monkeypatch, (*FAMILIES, EXTENSION)))
    assert "catalog.default_exports.kn-ontology.example-extension/0.1.0.schema.json: added" in (
        widened
    )


def test_a_changed_schema_digest_is_detected(
    baseline: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    released = {"catalog": baseline["catalog"]}
    changed = tuple(
        replace(row, model=ExampleRecord) if row is FAMILIES[2] else row for row in FAMILIES
    )
    findings = compare(released, _catalog_with(monkeypatch, changed))
    assert any(row.startswith(f"catalog.default_exports.{ONTOLOGY_SCHEMA}:") for row in findings)
    assert any(row.startswith("catalog.families:") for row in findings)


def test_committed_schema_files_keep_their_release_bytes(
    baseline: dict[str, Any], tmp_path: Path
) -> None:
    generate(tmp_path)
    assert schema_file_findings(baseline, tmp_path) == []
    (tmp_path / ONTOLOGY_SCHEMA).write_bytes(b"{}\n")
    (tmp_path / "kn-ontology.knowledge-graph/2.0.0.schema.json").unlink()
    (tmp_path / "kn-ontology.passage-catalog/2.0.0.schema.json").write_bytes(b"{}\n")
    assert schema_file_findings(baseline, tmp_path) == [
        "schemas/kn-ontology.knowledge-graph/2.0.0.schema.json: released schema file is missing",
        f"schemas/{ONTOLOGY_SCHEMA}: bytes differ from the release",
        "schemas/kn-ontology.passage-catalog/2.0.0.schema.json: bytes differ from the release",
    ]


def test_a_new_extension_is_compatible_and_a_changed_one_is_not(
    baseline: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    released = {"extensions": baseline["extensions"]}
    monkeypatch.setattr(outputs, "EXTENSION_FAMILIES", (*EXTENSION_FAMILIES, EXTENSION))
    assert compare(released, {"extensions": outputs.extensions()}) == []
    later = replace(EXTENSION_FAMILIES[0], version="9.0.0")
    monkeypatch.setattr(outputs, "EXTENSION_FAMILIES", (*EXTENSION_FAMILIES, later))
    assert compare(released, {"extensions": outputs.extensions()}) == []
    first = EXTENSION_FAMILIES[0]
    changed = (replace(first, model=ExampleRecord), *EXTENSION_FAMILIES[1:])
    monkeypatch.setattr(outputs, "EXTENSION_FAMILIES", changed)
    findings = compare(released, {"extensions": outputs.extensions()})
    path = f"{first.schema_id}/{first.version}.schema.json"
    assert f"extensions.families.{first.schema_id}.model" in " ".join(findings)
    assert any(row.startswith(f"extensions.exports.{path}:") for row in findings)


def test_extensions_are_opt_in_and_never_replace_a_released_schema(
    baseline: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "EXTENSION_FAMILIES", (EXTENSION,))
    assert compare({"catalog": baseline["catalog"]}, {"catalog": outputs.catalog()}) == []
    assert catalog.published_families() == (*FAMILIES, EXTENSION)
    exported = schema_exports(catalog.published_families())
    assert set(exported) == {*schema_exports(), f"{EXTENSION.schema_id}/0.1.0.schema.json"}
    clash = replace(EXTENSION, schema_id=FAMILIES[2].schema_id, version=FAMILIES[2].version)
    with pytest.raises(ValueError, match="two contract families export"):
        schema_exports((*FAMILIES, clash))


def test_surface_accepts_only_appending_to_the_extension_binding():
    family = {"type": "kn_ontology.contracts.catalog.ContractFamily"}

    def captured(values, name="EXTENSION_FAMILIES"):
        return {
            "surface": {
                "kn_ontology.contracts.catalog": {name: {"kind": "constant", "value": values}}
            }
        }

    released = captured([family])
    assert compare(released, captured([family, family])) == []
    for bad in ([], [None], [family, None], [None, family]):
        assert compare(released, captured(bad))
    assert compare(captured([family], "FAMILIES"), captured([family, family], "FAMILIES"))
