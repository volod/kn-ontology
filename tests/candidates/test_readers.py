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


def test_proposer_is_given_resolved_text_and_cannot_supply_partial_or_generic_labels() -> None:
    text = f"Plain prose {_MARKER} The Atlas Agency and the coastal weather."
    source = _source(text)
    proposed_text = []

    def propose(passage: str) -> list[tuple[int, int]]:
        proposed_text.append(passage)
        if "Atlas" not in passage:
            return []
        start = passage.index("Atlas")
        end = start + len("Atlas Agency")
        general = passage.index("coastal weather")
        return [
            (-1, 2),
            (0, len(passage) + 1),
            (start, start),
            (start + 1, end),
            (start, end - 1),
            (general, general + len("coastal weather")),
            (start - 1, end + 1),
        ]

    rows = collect_candidates(source, CandidateConfig(), Claims(), proposer=propose).candidates
    assert proposed_text == text.split(_MARKER)
    (found,) = [row for row in rows if row.evidence.method == "proposer"]
    assert found.label == "Atlas Agency" and found.term_type == "organization"
    assert text[found.evidence.char_start : found.evidence.char_end] == found.label


def test_printed_patterns_respect_enabled_types() -> None:
    source = _source(
        'Drift rate is defined as a change per hour. "Sample interval" is defined as a '
        "delay where q is a rate. It follows ISO 98765, reads 5 kg, and cites Orion Mission."
    )
    rows = collect_candidates(
        source, CandidateConfig(enabled_types=["concept", "parameter", "mission"]), Claims()
    ).candidates
    assert {(row.label, row.term_type, row.evidence.method) for row in rows} == {
        ("Drift rate", "concept", "defined-as"),
        ("Sample interval", "concept", "defined-as"),
        ("q", "parameter", "where-definition"),
        ("Orion Mission", "mission", "named-entity-pattern"),
    }
