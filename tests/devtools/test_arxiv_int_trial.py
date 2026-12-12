"""Acceptance and failure-path tests for the arxiv-int interchange trial."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from typing import Any

import pytest

from kn_ontology.contracts.anchors import AnchorDiagnostic, EvidenceAnchor, TextEvidence
from kn_ontology.devtools.arxiv_int.claims import CLAIMS, anchored_statements
from kn_ontology.devtools.arxiv_int.identity import identity_findings
from kn_ontology.devtools.arxiv_int.native import BINDING, CHUNKS, read_archive
from kn_ontology.devtools.arxiv_int.project import catalog, publish, resolver
from kn_ontology.devtools.arxiv_int.run import run
from kn_ontology.passages.search import PassageIndex

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "arxiv-int"
OLD, NEW = "docling-2.31.0", "docling-2.33.0"


@pytest.fixture
def native(tmp_path: Path) -> Path:
    return copytree(FIXTURE, tmp_path / "native")


def _repin(root: Path, rendition: str, path: str, data: bytes) -> None:
    """Replace one native file and its digest in the binding, as a re-export would."""
    binding = json.loads((root / BINDING).read_bytes())
    entry = next(row for row in binding["renditions"] if row["name"] == rendition)
    (root / entry["root"] / path).write_bytes(data)
    pin = next(row for row in entry["files"] if row["path"] == path)
    pin["sha256"] = sha256(data).hexdigest()
    (root / BINDING).write_text(json.dumps(binding, indent=2, sort_keys=True) + "\n")


def _read(out: Path, name: str) -> Any:
    return json.loads((out / name).read_bytes())


def test_the_trial_keeps_lineage_and_replays(tmp_path: Path) -> None:
    out = tmp_path / "run"
    report = run(out, FIXTURE)
    assert report["passed"] is True, report["checks"]
    lineage = _read(out, "renditions.json")
    assert isinstance(lineage, dict) and lineage["native_key_shared"] is True
    changes = sorted(row["change"] for row in lineage["chunks"])
    assert changes == ["collision", "new", "retired", "unchanged"]
    gaps = {row["native"]: row for row in _read(out, "selector-gaps.json")}
    assert gaps["bounding box"]["status"] == "record-field" and gaps["bounding box"]["exercised"]
    assert gaps["pages a chunk covers"]["observed"] == 2
    assert not gaps["sheet and cell range"]["exercised"]
    statements = _read(out, "statements.json")
    assert isinstance(statements, list)
    assert not set(statements[0]["statement_ids"]) & set(statements[1]["statement_ids"])
    with pytest.raises(ValueError, match="not empty"):
        run(out, FIXTURE)
    with pytest.raises(ValueError, match="outside"):
        run(FIXTURE / "out", FIXTURE)


def test_a_citation_names_its_rendition_and_every_occurrence() -> None:
    archive = read_archive(FIXTURE)
    published = publish(archive)
    current = catalog(published, archive, 1)
    (hit,) = PassageIndex(current).search("insulation resistance").hits
    reference = hit.passage.reference
    assert reference.revision_id == published.revisions[1].revision_id
    assert reference.source_id.endswith(archive.renditions[1].document.document_id)
    opened = resolver(published).resolve(reference)
    assert isinstance(opened, EvidenceAnchor) and isinstance(opened.evidence, TextEvidence)
    assert "180 megohm" in opened.evidence.text
    paths = {(row.silo_id, row.relative_path) for row in archive.renditions[1].links}
    assert paths == {(row.silo_id, row.relative_path) for row in archive.occurrences}
    archived = sha256((FIXTURE / "source" / "pump-p7-inspection.pdf").read_bytes()).hexdigest()
    assert {row.content_hash for row in archive.occurrences} == {archived}


def test_a_reused_chunk_id_opens_the_text_of_its_own_rendition() -> None:
    archive = read_archive(FIXTURE)
    published = publish(archive)
    old = catalog(published, archive, 0)
    query = "operator's commissioning sheet"
    hit = PassageIndex(old).search(query).hits[0]
    newer = PassageIndex(catalog(published, archive, 1)).search(query).hits[0]
    assert hit.passage.key == newer.passage.key
    assert hit.passage.passage_revision_id != newer.passage.passage_revision_id
    stale = resolver(published).resolve(hit.passage.reference)
    assert isinstance(stale, AnchorDiagnostic) and stale.code == "superseded-revision"
    kept = resolver(published).resolve(hit.passage.reference, allow_historical=True)
    assert isinstance(kept, EvidenceAnchor) and isinstance(kept.evidence, TextEvidence)
    assert "operator\u2019s" in kept.evidence.text and not kept.current


def test_native_files_are_read_in_place_and_checked(native: Path) -> None:
    archive = read_archive(native)
    published = publish(archive)
    rendition = archive.renditions[1]
    hit = PassageIndex(catalog(published, archive, 1)).search("maintenance log").hits[0]
    text = native / rendition.pin.root / rendition.text_path
    text.write_bytes(text.read_bytes().replace(b"log", b"LOG"))
    changed = resolver(published).resolve(hit.passage.reference)
    assert isinstance(changed, AnchorDiagnostic) and changed.code == "artifact-integrity"
    text.unlink()
    missing = resolver(published).resolve(hit.passage.reference)
    assert isinstance(missing, AnchorDiagnostic) and missing.code == "artifact-integrity"
    with pytest.raises(FileNotFoundError):
        read_archive(native)


def test_binding_refuses_changed_or_contradicting_rows(native: Path) -> None:
    rendition = read_archive(native).renditions[0]
    path = native / rendition.pin.root / CHUNKS
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="differ from the archive binding"):
        read_archive(native)
    path.write_bytes(path.read_bytes()[:-1])
    links = native / rendition.pin.root / "extract/occurrences.jsonl"
    data = links.read_bytes()
    _repin(
        native,
        OLD,
        "extract/occurrences.jsonl",
        data.replace(b'"document_id": "3', b'"document_id": "4'),
    )
    with pytest.raises(ValueError, match="name another document"):
        read_archive(native)
    _repin(native, OLD, "extract/occurrences.jsonl", data)
    binding = json.loads((native / BINDING).read_bytes())
    binding["renditions"][1]["tool_version"] = "Docling version: 9.9.9"
    (native / BINDING).write_text(json.dumps(binding))
    with pytest.raises(ValueError, match="another extractor or version"):
        read_archive(native)


def test_a_chunk_id_the_formula_does_not_reproduce_is_reported(native: Path) -> None:
    rendition = read_archive(native).renditions[1]
    chunk = rendition.chunks[0][0]
    for name in (CHUNKS, "chunk/chunks.metadata.jsonl"):
        data = (native / rendition.pin.root / name).read_bytes()
        _repin(native, NEW, name, data.replace(chunk.chunk_id.encode(), b"f" * 64))
    findings = identity_findings(read_archive(native))
    assert findings == [f"{NEW}: chunk {'f' * 64}"]
    report = run(native.parent / "out", native)
    assert report["passed"] is False
    assert isinstance(report["checks"], dict) and report["checks"]["identity_formulas"] is False


def test_a_quote_must_occur_exactly_once() -> None:
    archive = read_archive(FIXTURE)
    published = publish(archive)
    rendition, revision = archive.renditions[0], published.revisions[0]
    absent = replace(CLAIMS[2], quote="measured 9.9 mm/s")
    repeated = replace(CLAIMS[2], quote="4.2 mm/s")
    anchored = anchored_statements(rendition, revision, (CLAIMS[0], absent, repeated))
    assert anchored.unanchored == ("measured 9.9 mm/s", "4.2 mm/s")
    (row,) = anchored.report.record.statements
    (evidence,) = row.statement.evidence
    opened = resolver(published, 0).resolve(evidence)
    assert isinstance(opened, EvidenceAnchor) and isinstance(opened.evidence, TextEvidence)
    assert opened.evidence.text == CLAIMS[0].quote
