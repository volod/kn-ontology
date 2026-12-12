"""Score the paired lexical and map-assisted review runs against planted labels."""

from collections.abc import Callable
from dataclasses import asdict, dataclass

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.coverage import CoverageReport
from kn_ontology.contracts.passages import Passage
from kn_ontology.coverage.review import review_queue
from kn_ontology.devtools.nadra.cases import (
    QUESTIONS,
    TRIAGE,
    TRIAGE_ACTIONS,
    TRIAGE_PASSAGES,
    TriageCase,
)
from kn_ontology.devtools.nadra.fixture import SpanKey
from kn_ontology.maps.project import MapProjection
from kn_ontology.maps.retrieval import PASSAGE_LIMIT, ReviewedExpansion, ReviewedPassageHit


def span_key(passage: Passage) -> SpanKey:
    return passage.reference.source_id, passage.key


@dataclass(frozen=True, slots=True)
class Score:
    matched: int
    returned: int
    expected: int

    def output(self) -> dict[str, int | float]:
        return {
            **asdict(self),
            "precision": self.matched / self.returned if self.returned else 0.0,
            "recall": self.matched / self.expected if self.expected else 0.0,
        }


def _score[T](found: set[T], expected: set[T]) -> Score:
    return Score(len(found & expected), len(found), len(expected))


def _answer_questions(
    search: Callable[[str], tuple[ReviewedPassageHit, ...]],
) -> dict[str, object]:
    questions = []
    scores = []
    openings = 0
    for question in QUESTIONS:
        hits = search(question.query)
        openings += len(hits)
        score = _score({span_key(hit.passage) for hit in hits}, set(question.support))
        scores.append(score)
        questions.append(
            {
                "question": question.key,
                "score": score.output(),
                "ranked_evidence": [
                    {
                        "ref": reference_id(hit.passage.reference),
                        "passage": span_key(hit.passage),
                        "origin": asdict(hit.origin) if hit.origin else None,
                    }
                    for hit in hits
                ],
            }
        )
    totals = Score(
        sum(row.matched for row in scores),
        sum(row.returned for row in scores),
        sum(row.expected for row in scores),
    )
    return {
        **totals.output(),
        "complete_answers": sum(row.matched == row.expected for row in scores),
        "passage_openings": openings,
        "questions": questions,
    }


def _lexical_triage(projection: MapProjection) -> dict[str, object]:
    flagged: list[TriageCase] = []
    reviewed: dict[str, list[str]] = {}
    for case in TRIAGE:
        question = case.question
        hits = projection.index.search(question.query, limit=TRIAGE_PASSAGES).hits
        reviewed[question.key] = [reference_id(row.passage.reference) for row in hits]
        found = {span_key(row.passage) for row in hits}
        if not question.support or not set(question.support) <= found:
            flagged.append(case)
    flagged.sort(key=lambda row: (-row.priority, row.question.key))
    return _score_triage([row.question.key for row in flagged], reviewed)


def _map_triage(coverage: CoverageReport) -> dict[str, object]:
    reviewed = {
        finding.expectation.expectation_id: [
            cite.reference_id for cite in finding.evidence[:TRIAGE_PASSAGES]
        ]
        for finding in coverage.findings
    }
    ranked = [row.expectation.expectation_id for row in review_queue(coverage)]
    return _score_triage(ranked, reviewed)


def _score_triage(ranked: list[str], reviewed: dict[str, list[str]]) -> dict[str, object]:
    expected = {row.question.key for row in TRIAGE if row.status != "covered"}
    followed = ranked[:TRIAGE_ACTIONS]
    return {
        **_score(set(followed), expected).output(),
        "expectation_inspections": len(reviewed),
        "passage_openings": sum(len(rows) for rows in reviewed.values()),
        "follow_ups": len(followed),
        "ranked_flags": ranked,
        "followed_flags": followed,
        "inspected_references": reviewed,
    }


def compare(projection: MapProjection, coverage: CoverageReport) -> dict[str, object]:
    def lexical(query: str) -> tuple[ReviewedPassageHit, ...]:
        return tuple(
            ReviewedPassageHit(row.passage)
            for row in projection.index.search(query, limit=PASSAGE_LIMIT).hits
        )

    return {
        "answers": {
            "lexical": _answer_questions(lexical),
            "maps": _answer_questions(ReviewedExpansion(projection).search),
        },
        "triage": {
            "lexical": _lexical_triage(projection),
            "maps": _map_triage(coverage),
        },
    }
