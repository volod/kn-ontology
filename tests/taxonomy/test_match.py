"""Check exact Unicode matching and the evidence behind a book acronym expansion."""

from pathlib import Path

from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.contracts.taxonomy import TaxonomyMapping
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Claims, Span, TermClaim
from kn_ontology.ontology.documents import DocRole, SourceDoc
from kn_ontology.taxonomy.input import load_scheme, read_scheme_input
from kn_ontology.taxonomy.match import propose_mappings
from kn_ontology.taxonomy.terms import BookTerms
from kn_ontology.testing import MemoryEvidenceSource, markdown_document, scheme_manifest


def _doc(text: str, role: DocRole, page: int) -> SourceDoc:
    return markdown_document(
        f"doc-{page}",
        text,
        role,
        page=PageLocator(kind="page", page=page, block_id=f"p{page:04d}-b0000"),
        note=NoteLocator(kind="note", file="content/terms.md", anchor=f"p{page:04d}"),
    )


def test_normalized_match_and_changed_printed_evidence(tmp_path: Path) -> None:
    path = tmp_path / "terms.csv"
    path.write_text(
        "id,pref_label,alt_labels,broader\ndpi,DPI,,\ncafe,Cafe\u0301,,\n", encoding="utf-8"
    )
    spec = read_scheme_input(scheme_manifest(path, "terms"))
    scheme = load_scheme(spec, tmp_path)

    def match(definition: str) -> dict[str, TaxonomyMapping]:
        glossary = _doc(
            f"Detector Pulse Integrator: {definition}\nCaf\u00e9: The operations room.",
            "glossary",
            1,
        )
        acronyms = _doc("DPI: Detector Pulse Integrator", "acronyms", 2)
        source = MemoryEvidenceSource("a" * 64, (glossary, acronyms))
        integrator = "Detector Pulse Integrator"
        cafe = "Caf\u00e9"
        cafe_start = glossary.text.index(cafe)
        claims = Claims(
            terms=[
                TermClaim(
                    Span(glossary, 0, len(integrator)),
                    "glossary",
                    "glossary",
                    definition=Span(glossary, len(integrator) + 2, glossary.text.index("\n")),
                ),
                TermClaim(
                    Span(glossary, cafe_start, cafe_start + len(cafe)), "glossary", "glossary"
                ),
            ]
        )
        terms = BookTerms(source, collect_candidates(source, CandidateConfig(), claims))
        return {
            row.reference_id: row
            for row in propose_mappings(assemble_ontology(source, claims), terms, scheme)
        }

    mappings = match("A counter that integrates pulses.")
    assert mappings["cafe"].kind == "exactMatch"
    row = mappings["dpi"]
    assert row.kind == "closeMatch" and row.method == "book-acronym"
    assert {span.page_number for span in row.evidence} == {1, 2}
    assert row.book_match == "Detector Pulse Integrator" and row.reference_match == "DPI"
    revised = match("A redundant counter that integrates pulses.")
    assert revised["dpi"].mapping_id != row.mapping_id
    assert revised["cafe"].mapping_id == mappings["cafe"].mapping_id
