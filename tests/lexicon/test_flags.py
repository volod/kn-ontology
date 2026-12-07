from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.lexicon.consistency import consistency_flags
from kn_ontology.lexicon.evidence import RecognitionText
from kn_ontology.lexicon.labels import lexicon_flags
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Claims
from kn_ontology.testing import MemoryEvidenceSource, markdown_document, planted_source


def test_near_miss_points_to_the_observed_and_expected_passages() -> None:
    source, claims = planted_source()
    book = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)

    def confusion(label: str, observed: str, index: int) -> str | None:
        return "letter-digit" if label[index] == "l" and observed[index] == "1" else None

    readable = RecognitionText(source, confusion)
    flags = list(lexicon_flags(readable, book, candidates, None))
    assert [(row.reason, row.observed, row.expected, row.confusion) for row in flags] == [
        ("near-miss", "Pu1se probe", "Pulse probe", "letter-digit"),
    ]
    assert [readable.text(span) for span in flags[0].evidence] == ["Pu1se probe", "Pulse probe"]


def test_conflicting_acronym_expansion_is_advisory() -> None:
    source = MemoryEvidenceSource.from_documents(
        markdown_document("acronyms.md", "DPI: Detector Pulse Integrator\n", "acronyms"),
        markdown_document("body.md", "A Digital Pulse Indicator (DPI) was calibrated.\n"),
    )
    candidates = collect_candidates(source, CandidateConfig(), Claims())
    flags = list(consistency_flags(RecognitionText(source), candidates))
    assert [(row.reason, row.expected, row.observed) for row in flags] == [
        ("acronym-expansion", "DPI: Detector Pulse Integrator", "DPI: Digital Pulse Indicator"),
    ]
