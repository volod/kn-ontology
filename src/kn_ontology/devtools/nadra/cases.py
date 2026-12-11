"""Frozen questions, curator labels, and paired evidence and triage budgets."""

from dataclasses import asdict, dataclass

from kn_ontology.contracts.coverage import (
    CoverageProfile,
    CoverageScope,
    Expectation,
    PassageRule,
    RelationRule,
    Rule,
    Status,
)
from kn_ontology.contracts.profiles import profile_ref
from kn_ontology.devtools.nadra.curation import BASIN, DOMAIN, GAUGE, NOTCH
from kn_ontology.devtools.nadra.fixture import FIELD, ORCHARD, TERRACE, TRIAL, SpanKey
from kn_ontology.maps.retrieval import PASSAGE_LIMIT
from kn_ontology.testing.statements import lit, obj

SCOPE = CoverageScope(scope_id="nadra:curator")
TRIAGE_PASSAGES = 3
TRIAGE_ACTIONS = 3
GAP = "gauge-verification"


@dataclass(frozen=True, slots=True)
class Question:
    key: str
    prompt: str
    query: str
    support: tuple[SpanKey, ...]


_DEFINITION = ((ORCHARD, "definition"),)
_DRAINAGE = (*_DEFINITION, (TERRACE, "local-term"), (TERRACE, "spillway"))
QUESTIONS = (
    Question("definition", "What is a mulch basin?", "mulch basin", _DEFINITION),
    Question(
        "drainage", "How does a mulch basin drain on terraces?", "mulch basin drainage", _DRAINAGE
    ),
    Question(
        "clearing",
        "When should silt be cleared from the outlet?",
        "silt stone lined outlet heavy rain",
        ((TERRACE, "clearing"),),
    ),
    Question(
        "gauge",
        "What did the crew install at the outlet?",
        "crew installed flow gauge",
        ((FIELD, "gauge"),),
    ),
)


@dataclass(frozen=True, slots=True)
class TriageCase:
    question: Question
    rule: Rule
    rationale: str
    priority: int
    status: Status

    def expectation(self) -> Expectation:
        return Expectation(
            expectation_id=self.question.key,
            question=self.question.prompt,
            rationale=self.rationale,
            criterion=self.rule,
            relevance=self.priority,
        )


TRIAGE = (
    TriageCase(
        Question(
            GAP,
            "Did the flow gauge pass its bucket test?",
            "flow gauge bucket test",
            ((TRIAL, "verification"),),
        ),
        RelationRule(kind="relation", subject=GAUGE, property="bucket-test", value=lit("passed")),
        "Confirm the gauge works before comparing readings.",
        100,
        "missing",
    ),
    TriageCase(
        QUESTIONS[1],
        RelationRule(kind="relation", subject=BASIN, property="drains-to"),
        "Connect the orchard description to the terrace installation.",
        90,
        "covered",
    ),
    TriageCase(
        Question("runoff", "Is runoff reduction verified?", "leaf collar runoff measurements", ()),
        RelationRule(
            kind="relation", subject=BASIN, property="runoff-effect", value=lit("reduced")
        ),
        "Check the field hypothesis against paired measurements.",
        80,
        "weak",
    ),
    TriageCase(
        Question("salinity", "Is there a salinity threshold?", "salinity threshold", ()),
        PassageRule(kind="passage", query="salinity threshold"),
        "Find a threshold before interpreting completed forms.",
        70,
        "weak",
    ),
    TriageCase(
        QUESTIONS[0],
        PassageRule(kind="passage", query="mulch basin is a shallow ring"),
        "Give readers a grounded definition.",
        60,
        "covered",
    ),
    TriageCase(
        Question(
            "inspection",
            "What should be inspected before filling?",
            "inspect spill notch filling mulch basin",
            ((ORCHARD, "inspection"),),
        ),
        RelationRule(kind="relation", subject=BASIN, property="inspect", value=obj(NOTCH)),
        "Identify the pre-filling check in the orchard manual.",
        50,
        "covered",
    ),
)
PROFILE = CoverageProfile(
    namespace="nadra-irrigation",
    version="1.0.0",
    domain=profile_ref(DOMAIN),
    expectations=tuple(row.expectation() for row in TRIAGE),
)


def protocol() -> dict[str, object]:
    return {
        "version": 1,
        "questions": [asdict(row) for row in QUESTIONS],
        "triage": [
            {
                "question": asdict(row.question),
                "expected_status": row.status,
                "priority": row.priority,
            }
            for row in TRIAGE
        ],
        "answer_passages_per_question": PASSAGE_LIMIT,
        "triage_passages_per_expectation": TRIAGE_PASSAGES,
        "triage_follow_ups": TRIAGE_ACTIONS,
        "lexical_triage": (
            "Flag expectations whose top passages lack complete labeled support. "
            "Rank flagged rows by the shared curator relevance and then ID."
        ),
        "map_triage": "Inspect cited findings and take the first rows of the coverage review queue.",
    }
