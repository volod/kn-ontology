"""Candidate reader controls for text shapes and uncertainty."""

import re
from dataclasses import replace

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.ontology.claims import Claims
from kn_ontology.ontology.documents import DocRole
from kn_ontology.testing import MemoryEvidenceSource, markdown_document

_MARKER = "[[unresolved]]"


def _source(text: str, role: DocRole = "body", *, tainted: bool = False) -> MemoryEvidenceSource:
    markers = tuple((match.start(), match.end()) for match in re.finditer(re.escape(_MARKER), text))
    doc = markdown_document(
        "sample.md",
        text,
        role,
        tainted=tainted,
        markers=markers,
        page=PageLocator(kind="page", page=1, block_id="p0001-b0000"),
        note=NoteLocator(kind="note", file="content/x.md", anchor="p0001"),
    )
    return MemoryEvidenceSource.from_documents(doc)


def test_candidate_units_and_latex_symbols_in_lists() -> None:
    source = _source(
        r"| $\lambda$ | Wavelength | m |"
        + "\n"
        + r"$\rho$: Density [kg/m^3]."
        + "\n"
        + "N: Normal force.\nPa: pascal.",
        "symbols",
    )
    record = collect_candidates(source, CandidateConfig(), Claims())
    assert {(row.label, row.term_type) for row in record.candidates} == {
        (r"\lambda", "symbol"),
        (r"\rho", "symbol"),
        ("kg/m^3", "unit"),
        ("m", "unit"),
        ("N", "symbol"),
        ("Pa", "unit"),
    }


def test_markers_refuse_partial_matches_and_entire_tainted_blocks() -> None:
    text = f"ISO 98765{_MARKER} follows ISO 23456. Lag{_MARKER} window is open."
    source = _source(text)
    config = CandidateConfig(gazetteer={"lag window": "concept"})
    assert [row.label for row in collect_candidates(source, config, Claims()).candidates] == [
        "ISO 23456"
    ]
    doc = source.docs[0]
    tainted = _source(text, tainted=True)
    assert not collect_candidates(tainted, config, Claims()).candidates
    # Whitespace between blocks must not turn the two blocks into one proposed label.
    split = text.index("window")
    fragments = (
        replace(doc.fragments[0], char_end=split - 1),
        replace(
            doc.fragments[0],
            page=PageLocator(kind="page", page=1, block_id="p0001-b0001"),
            char_start=split,
        ),
    )
    fragmented = replace(source, docs=(replace(doc, fragments=fragments),))
    assert [row.label for row in collect_candidates(fragmented, config, Claims()).candidates] == [
        "ISO 23456"
    ]


def test_reference_normalization_preserves_exact_source_label() -> None:
    source = _source("The Cafe\u0301   Lattice sits beside Cafeteria Lattice.")
    config = CandidateConfig(gazetteer={"caf\u00e9 lattice": "concept"})
    found = collect_candidates(source, config, Claims()).candidates
    assert [row.label for row in found] == ["Cafe\u0301   Lattice"]
