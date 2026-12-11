"""Score exact cited spans and apply the frozen held-out decision."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from statistics import mean, median

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.contracts.anchors import AnchorDiagnostic, TextEvidence, reference_id
from kn_ontology.devtools.retrieval_eval.fixture import Question
from kn_ontology.devtools.retrieval_eval.protocol import P95_CEILING_NS, P95_OVERHEAD_NS
from kn_ontology.maps.retrieval import PASSAGE_LIMIT, ReviewedPassageHit

_PERCENTILE = 95
_PERCENT = 100


@dataclass(frozen=True, slots=True)
class Scored:
    citations: tuple[dict[str, object], ...]
    found: frozenset[str]
    recall: Fraction
    invalid: frozenset[str]
    elapsed_ns: tuple[int, ...]

    @property
    def all_required(self) -> bool:
        return self.recall == 1

    def output(self) -> dict[str, object]:
        return {
            "recall_at_10": float(self.recall),
            "all_required_at_10": self.all_required,
            "matched_required_ids": sorted(self.found),
            "citations": self.citations,
            "latency": latency(self.elapsed_ns),
            "latency_samples_ns": self.elapsed_ns,
        }


@dataclass(frozen=True, slots=True)
class Comparison:
    question: Question
    lexical: Scored
    graph: Scored

    def output(self) -> dict[str, object]:
        return {
            "question": asdict(self.question),
            "lexical": self.lexical.output(),
            "graph": self.graph.output(),
            "added_required_ids": sorted(self.graph.found - self.lexical.found),
            "lost_required_ids": sorted(self.lexical.found - self.graph.found),
            "new_invalid_citation_ids": sorted(self.graph.invalid - self.lexical.invalid),
        }


def _cite(rank: int, hit: ReviewedPassageHit, resolver: EvidenceResolver) -> dict[str, object]:
    row = hit.passage
    outcome = resolver.resolve(row.reference)
    problem: str | None = None
    if isinstance(outcome, AnchorDiagnostic):
        problem = outcome.code
    elif not isinstance(outcome.evidence, TextEvidence) or outcome.evidence.text != row.text:
        problem = "text-mismatch"
    return {
        "rank": rank,
        "passage_id": row.passage_id,
        "reference_id": reference_id(row.reference),
        "reference": row.reference.model_dump(mode="json"),
        "graph_origin": asdict(hit.origin) if hit.origin is not None else None,
        "citation_problem": problem,
    }


def score(
    question: Question,
    hits: Sequence[ReviewedPassageHit],
    resolver: EvidenceResolver,
    elapsed: tuple[int, ...],
) -> Scored:
    if len(hits) > PASSAGE_LIMIT:
        raise ValueError("retrieval exceeded the frozen passage budget")
    citations = tuple(_cite(rank, hit, resolver) for rank, hit in enumerate(hits, start=1))
    valid: set[str] = set()
    invalid: set[str] = set()
    for row, hit in zip(citations, hits, strict=True):
        ids = valid if row["citation_problem"] is None else invalid
        ids.add(reference_id(hit.passage.reference))
    required = frozenset(question.required)
    found = required & valid
    return Scored(
        citations, found, Fraction(len(found), len(required)), frozenset(invalid), elapsed
    )


def p95(samples: Sequence[int]) -> int:
    return sorted(samples)[(_PERCENTILE * len(samples) - 1) // _PERCENT]


def latency(samples: Sequence[int]) -> dict[str, int | float]:
    return {"samples": len(samples), "p50_ns": median(samples), "p95_ns": p95(samples)}


def _samples(rows: Sequence[Scored]) -> tuple[int, ...]:
    return tuple(ns for row in rows for ns in row.elapsed_ns)


def summarize(rows: Sequence[Scored]) -> dict[str, object]:
    return {
        "questions": len(rows),
        "macro_recall_at_10": float(mean(row.recall for row in rows)),
        "all_required_at_10": mean(row.all_required for row in rows),
        "all_required_count": sum(row.all_required for row in rows),
        "citations": sum(len(row.citations) for row in rows),
        "invalid_citations": sum(
            cite["citation_problem"] is not None for row in rows for cite in row.citations
        ),
        "latency": latency(_samples(rows)),
    }


def decision(rows: Sequence[Comparison]) -> dict[str, bool]:
    lexical = [row.lexical for row in rows]
    graph = [row.graph for row in rows]
    lexical_p95 = p95(_samples(lexical))
    graph_p95 = p95(_samples(graph))
    return {
        "macro_recall_improved": sum(row.recall for row in graph)
        > sum(row.recall for row in lexical),
        "all_required_improved": sum(row.all_required for row in graph)
        > sum(row.all_required for row in lexical),
        "single_hop_spans_preserved": all(
            row.lexical.found <= row.graph.found for row in rows if row.question.hops == 1
        ),
        "no_new_invalid_citations": all(row.graph.invalid <= row.lexical.invalid for row in rows),
        "p95_within_ceiling": graph_p95 <= P95_CEILING_NS,
        "p95_overhead_within_ceiling": graph_p95 - lexical_p95 <= P95_OVERHEAD_NS,
    }
