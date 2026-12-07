from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.contracts.evidence import PageLocator
from kn_ontology.lexicon.consistency import consistency_flags
from kn_ontology.lexicon.evidence import RecognitionText
from kn_ontology.lexicon.labels import lexicon_flags
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Claims, Locator, Span, TermClaim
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


def test_symbol_units_compare_same_sentence_and_normalize_exponents() -> None:
    source = MemoryEvidenceSource.from_documents(
        markdown_document("symbols", "q: Flow rate [m/s]\nr: Radius [m^2]", "symbols"),
        markdown_document(
            "body",
            "where q is flow in (km/h). Later measurements used [m/s].\n"
            "where r denotes radius in [m\u00b2].\n"
            "where z represents altitude in [km].",
        ),
    )
    candidates = collect_candidates(source, CandidateConfig(), Claims())
    readable = RecognitionText(source)
    (flag,) = consistency_flags(readable, candidates)
    assert (flag.reason, flag.observed, flag.expected) == ("symbol-unit", "q: km/h", "q: m/s")
    assert [readable.text(row) for row in flag.evidence] == ["km/h", "q", "m/s", "q"]


def test_conflicting_printed_expansions_without_an_apparatus_are_reported() -> None:
    source = MemoryEvidenceSource.from_documents(
        markdown_document(
            "body", "Detector Pulse Integrator (DPI). Digital Pulse Indicator (DPI)."
        ),
    )
    candidates = collect_candidates(source, CandidateConfig(), Claims())
    (flag,) = consistency_flags(RecognitionText(source), candidates)
    assert (flag.expected, flag.observed) == (
        "DPI: Detector Pulse Integrator",
        "DPI: Digital Pulse Indicator",
    )


def test_missing_index_mapping_and_readable_page_absence_are_distinct() -> None:
    doc = markdown_document("index", "Sensor 12, 14, 16, 18", "index")
    locators = [
        Locator(printed, page, Span(doc, start, start + len(printed)), "Sensor")
        for printed, page, start in (("12", None, 7), ("14", 2, 11), ("16", 3, 15), ("18", 4, 19))
    ]
    source = MemoryEvidenceSource.from_documents(
        doc,
        markdown_document(
            "absent",
            "The Senor was calibrated.",
            page=PageLocator(kind="page", page=2, block_id="absent"),
        ),
        markdown_document(
            "present",
            "The Sensors were calibrated.",
            page=PageLocator(kind="page", page=4, block_id="present"),
        ),
    )
    claims = Claims(terms=[TermClaim(Span(doc, 0, 6), "index", "index", locators=locators)])
    book = assemble_ontology(source, claims)
    candidates = collect_candidates(source, CandidateConfig(), claims)
    flags = list(lexicon_flags(RecognitionText(source), book, candidates, None))
    assert [(row.reason, row.observed, row.target_page) for row in flags] == [
        ("mapping-gap", "12", None),
        ("near-miss", "Senor", None),
        ("index-term-absent", "14", 2),
    ]
