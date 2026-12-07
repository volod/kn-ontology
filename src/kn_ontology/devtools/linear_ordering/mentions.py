"""Find first-mention candidates in the original source coordinates."""

import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.ontology.documents import SourceDoc
from kn_ontology.ontology.terms import concept_key

MentionStatus = Literal["eligible", "ambiguous", "unresolved-source"]
_METHOD = "linear-ordering-evaluation"


@dataclass(frozen=True, slots=True)
class Mention:
    doc_id: str
    char_start: int
    char_end: int
    text: str
    candidates: tuple[str, ...]
    status: MentionStatus
    evidence: tuple[EvidenceSpan, ...]


@dataclass(slots=True)
class _Match:
    start: int
    end: int
    candidates: set[str]
    crossing: bool = False


def scan_mentions(
    docs: Sequence[SourceDoc], ontology: BookOntology
) -> dict[str, tuple[Mention, ...]]:
    """Read whole labels and aliases, withholding crossings between maximal matches."""
    names = _names(ontology)
    if not names:
        return {doc.doc_id: () for doc in docs}
    labels = sorted(names, key=lambda name: (-len(name), name))
    alternatives = ("[ \t]+".join(map(re.escape, label.split())) for label in labels)
    pattern = re.compile(r"(?<!\w)(?=((?ai:" + "|".join(alternatives) + r")(?!\w)))")
    return {doc.doc_id: tuple(_scan(doc, pattern, names)) for doc in docs}


def _names(ontology: BookOntology) -> dict[str, tuple[str, ...]]:
    owners: dict[str, set[str]] = defaultdict(set)
    for concept in ontology.concepts:
        for label in (concept.label, *(alias.label for alias in concept.aliases)):
            owners[concept_key(label)].add(concept.concept_id)
    for proposal in ontology.proposals:
        if (
            proposal.kind == "alias"
            and proposal.reason in ("ambiguous-alias", "ambiguous-term")
            and len(set(proposal.candidates)) > 1
        ):
            owners[concept_key(proposal.label)].update(proposal.candidates)
    return {label: tuple(sorted(ids)) for label, ids in owners.items() if label and ids}


def _scan(
    doc: SourceDoc, pattern: re.Pattern[str], names: dict[str, tuple[str, ...]]
) -> Iterator[Mention]:
    for match in _maximal_matches(doc.text, pattern, names):
        start, end = match.start, match.end
        evidence = (
            [] if doc.borders_marker(start, end) else doc.resolved(start, end, "term", _METHOD)
        )
        status: MentionStatus = "unresolved-source"
        if evidence:
            status = "ambiguous" if match.crossing or len(match.candidates) > 1 else "eligible"
        yield Mention(
            doc.doc_id,
            start,
            end,
            doc.text[start:end],
            tuple(sorted(match.candidates)),
            status,
            tuple(evidence),
        )


def _maximal_matches(
    text: str, pattern: re.Pattern[str], names: dict[str, tuple[str, ...]]
) -> Iterator[_Match]:
    current: _Match | None = None
    for hit in pattern.finditer(text):
        start, end = hit.span(1)
        if current is None or start >= current.end:
            if current is not None:
                yield current
            current = _Match(start, end, set(names[concept_key(hit[1])]))
        elif end > current.end:
            current.end = end
            current.candidates.update(names[concept_key(hit[1])])
            current.crossing = True
    if current is not None:
        yield current
