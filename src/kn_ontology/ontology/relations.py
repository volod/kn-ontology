"""Accept a relationship only when the book names both ends as one concept each.

A body statement whose ends are both unknown words says nothing about the book's terms and is
dropped. One known end and one unknown end is a proposal: the book may be relating its term to
something it never defines. An index sub-entry that names no term is a locator, not a relation.
"""

from kn_ontology.contracts.evidence import EvidenceRole, EvidenceSpan
from kn_ontology.contracts.ontology import (
    ProposalReason,
    RelationKind,
    Relationship,
    relationship_identity,
)
from kn_ontology.ontology.book import Book, sorted_evidence
from kn_ontology.ontology.claims import RelationClaim

_STRUCTURAL: frozenset[RelationKind] = frozenset({"index-subentry"})
_CROSS_REFERENCES = frozenset({"glossary-see-also", "index-see-also", "index-see"})
_SYMMETRIC: frozenset[RelationKind] = frozenset({"related"})


Merged = dict[tuple[RelationKind, str, str], tuple[set[str], list[EvidenceSpan]]]


def accept_relations(book: Book, claims: list[RelationClaim]) -> list[Relationship]:
    """The accepted relationships, merged by kind and ends; the rest are proposals."""
    merged: Merged = {}
    for claim in claims:
        role: EvidenceRole = "cross-reference" if claim.method in _CROSS_REFERENCES else "statement"
        evidence = claim.statement.evidence(role, claim.method)
        ends = _decide(book, claim, evidence)
        if ends is None:
            continue
        left, right = ends
        methods, rows = merged.setdefault((claim.kind, left, right), (set(), []))
        methods.add(claim.method)
        rows.extend(evidence)
    accepted: list[Relationship] = []
    for (kind, left, right), (methods, rows) in sorted(merged.items()):
        found = relationship_identity(book.source, kind, left, right)
        # Merged by kind and ends, so a repeated key can only be a collision.
        if not book.ledger.admit(found):
            raise ValueError(f"relationship key {found.text} names two relationships")
        accepted.append(
            Relationship(
                relationship_id=found.text,
                kind=kind,
                basis="structural" if kind in _STRUCTURAL else "asserted",
                subject=left,
                object=right,
                method="+".join(sorted(methods)),
                evidence=sorted_evidence(rows),
            )
        )
    return accepted


def _decide(
    book: Book, claim: RelationClaim, evidence: list[EvidenceSpan]
) -> tuple[str, str] | None:
    """The two concepts the claim relates, or none after proposing why not."""
    if claim.statement.tainted or claim.subject.tainted or claim.obj.tainted:
        _propose(book, claim, "unresolved-text", evidence, [])
        return None
    subject = _ends(book, claim, subject=True)
    obj = _ends(book, claim, subject=False)
    if not subject or not obj:
        if claim.kind not in _STRUCTURAL and (subject or obj):
            _propose(book, claim, "ungrounded-endpoint", evidence, subject or obj)
        return None
    if len(subject) > 1 or len(obj) > 1:
        _propose(book, claim, "ambiguous-term", evidence, sorted({*subject, *obj}))
        return None
    left, right = subject[0], obj[0]
    if left == right:
        return None
    if claim.kind in _SYMMETRIC and right < left:
        return right, left
    return left, right


def _ends(book: Book, claim: RelationClaim, *, subject: bool) -> list[str]:
    if subject and claim.claim is not None and id(claim.claim) in book.of_claim:
        return [book.of_claim[id(claim.claim)]]
    return book.resolve((claim.subject if subject else claim.obj).text)


def _propose(
    book: Book,
    claim: RelationClaim,
    reason: ProposalReason,
    evidence: list[EvidenceSpan],
    candidates: list[str],
) -> None:
    book.propose(
        "relationship",
        reason,
        claim.method,
        claim.statement.readable,
        evidence,
        relation=claim.kind,
        subject=claim.subject.readable,
        obj=claim.obj.readable,
        candidates=candidates,
    )
