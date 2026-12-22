import json
import subprocess
import sys
from pathlib import Path

from kn_ontology.contracts.catalog import EXTENSION_FAMILIES
from kn_ontology.devtools.compatibility import probe
from kn_ontology.devtools.compatibility.check import BASELINE_RELATIVE, check, load_capture
from kn_ontology.devtools.compatibility.compare import compare
from kn_ontology.devtools.project_root import discover_project_root

ROOT = discover_project_root(Path(__file__).parent)
# The default binding of release 3.0.0: each family with the version that carries its keys.
RELEASED_FAMILIES = {
    "kn-ontology.corpus-graph": "2.0.0",
    "kn-ontology.knowledge-graph": "2.0.0",
    "kn-ontology.ontology": "2.0.0",
    "kn-ontology.taxonomy-mappings": "2.0.0",
    "kn-ontology.term-candidates": "1.0.0",
}


def _baseline() -> dict[str, object]:
    return load_capture(ROOT / BASELINE_RELATIVE)


def test_installed_library_and_committed_schemas_match_the_release() -> None:
    current, findings = check(_baseline(), ROOT / "schemas")
    assert findings == []
    assert current == probe.capture()


def test_probe_loads_as_a_top_level_package_in_an_isolated_interpreter(tmp_path: Path) -> None:
    """The way the probe captures a release install that lacks the compatibility package."""
    devtools = Path(probe.__file__).parents[1]
    out = tmp_path / "capture.json"
    command = [sys.executable, "-I", "-c", probe.LAUNCHER, str(devtools), "--out", str(out)]
    subprocess.run(command, cwd=tmp_path, capture_output=True, check=True)
    assert compare(_baseline(), json.loads(out.read_bytes())) == []


def test_clean_environment_script_uses_the_probe_launcher() -> None:
    script = (ROOT / "scripts/release-compatibility.sh").read_text(encoding="ascii")
    assert f"LAUNCHER='{probe.LAUNCHER}'" in script


def test_baseline_pins_the_released_binding() -> None:
    baseline = _baseline()
    catalog = baseline["catalog"]
    assert isinstance(catalog, dict)
    assert {row["schema_id"]: row["version"] for row in catalog["families"]} == RELEASED_FAMILIES
    assert [row["schema_id"] for row in catalog["families"]] == list(RELEASED_FAMILIES)
    assert sorted(catalog["default_exports"]) == [
        f"{schema_id}/{version}.schema.json" for schema_id, version in RELEASED_FAMILIES.items()
    ]
    extensions = baseline["extensions"]
    assert isinstance(extensions, dict)
    released_extensions = [
        "kn-ontology.source-snapshot",
        "kn-ontology.evidence-anchors",
        "kn-ontology.domain-profile",
        "kn-ontology.statements",
        "kn-ontology.passage-catalog",
        "kn-ontology.knowledge-map",
        "kn-ontology.coverage-profile",
        "kn-ontology.coverage-report",
        "kn-ontology.coverage-review",
        "kn-ontology.key-registry",
    ]
    assert sorted(extensions["families"]) == sorted(released_extensions)
    current = [row.schema_id for row in EXTENSION_FAMILIES]
    assert current[: len(released_extensions)] == released_extensions
    assert len(extensions["exports"]) == len(released_extensions)
    outputs = baseline["outputs"]
    assert isinstance(outputs, dict)
    for slug in ("pulse", "thermal"):
        book = outputs[slug]
        assert "Sensor" in book["concept-ids"].values()
        assert all(key.startswith("c-001") for key in book["concept-ids"])
        assert book["evidence-locators"] and len(book["vault"]) == 4
    surface = baseline["surface"]
    assert isinstance(surface, dict)
    assert "EvidenceSource" in surface["kn_ontology.port"]
    assert "assemble_ontology" in surface["kn_ontology.ontology.assemble"]
