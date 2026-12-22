"""Explicit review of statements and identity proposals through the producer's review store.

Every input starts ``proposed``; only a recorded decision changes its state. A proposal becomes
``accepted`` or ``rejected``. An accepted statement can later become ``superseded`` by another
accepted statement, which the decision names. Rejected and superseded rows are final, and they
keep their evidence.

Decisions apply in causal order: each names the decision recorded just before it as
``previous``, so a log has one root and one head. Neither ``decided_at`` nor a key value ever
orders the log, and a log that forks, misses a predecessor, or has several roots is a conflict.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from pydantic import TypeAdapter

from kn_ontology.contracts.statement_set import (
    ReviewDecision,
    StatementState,
    Verdict,
    is_identity,
    make_decision,
)
from kn_ontology.port import ReviewStore

STATEMENT_DECISIONS_NAME = "statement-decisions.json"
PROPOSED: StatementState = "proposed"
_ADAPTER = TypeAdapter(list[ReviewDecision])
# The state a verdict moves a target from, and the state it moves it to.
_TRANSITIONS: dict[str, tuple[StatementState, StatementState]] = {
    "accepted": (PROPOSED, "accepted"),
    "rejected": (PROPOSED, "rejected"),
    "superseded": ("accepted", "superseded"),
}
# A further check of one decision against the states before it: a reason to refuse, or None.
Guard = Callable[[ReviewDecision, Mapping[str, StatementState]], str | None]


class ReviewOrderError(ValueError):
    """A decision log whose causal order is not one chain: an explicit conflict."""


@dataclass
class ReviewOutcome:
    """The states the applied decisions set, and each refused decision with its reason."""

    states: dict[str, StatementState] = field(default_factory=dict)
    applied: list[ReviewDecision] = field(default_factory=list)
    refused: list[tuple[ReviewDecision, str]] = field(default_factory=list)

    def state(self, target: str) -> StatementState:
        return self.states.get(target, PROPOSED)

    def decisions_of(self, target: str) -> list[str]:
        return [row.decision_id for row in self.applied if row.target == target]

    def replacement(self, target: str) -> str | None:
        return next(
            (
                row.superseded_by
                for row in self.applied
                if row.target == target and row.superseded_by
            ),
            None,
        )


@dataclass
class DecisionLog:
    """Decisions in the order a reviewer records them, each after the previous head."""

    head: str | None = None
    rows: list[ReviewDecision] = field(default_factory=list)

    def record(
        self,
        target: str,
        verdict: Verdict,
        *,
        reviewer: str,
        reason: str,
        decided_at: str,
        superseded_by: str | None = None,
    ) -> ReviewDecision:
        row = make_decision(
            target,
            verdict,
            reviewer=reviewer,
            reason=reason,
            decided_at=decided_at,
            superseded_by=superseded_by,
            previous=self.head,
        )
        self.head = row.decision_id
        self.rows.append(row)
        return row


def decision_order(decisions: Iterable[ReviewDecision]) -> list[ReviewDecision]:
    """The distinct decisions of one complete log, root first, each after its predecessor."""
    unique: dict[str, ReviewDecision] = {}
    for row in decisions:
        if unique.setdefault(row.decision_id, row) != row:
            raise ReviewOrderError(f"two decisions share the key {row.decision_id}")
    successor: dict[str | None, ReviewDecision] = {}
    for row in unique.values():
        if row.previous is not None and row.previous not in unique:
            raise ReviewOrderError(f"{row.decision_id} follows an unrecorded decision")
        if successor.setdefault(row.previous, row) is not row:
            where = "several roots" if row.previous is None else f"a fork after {row.previous}"
            raise ReviewOrderError(f"the decision log has {where}")
    ordered: list[ReviewDecision] = []
    current = successor.get(None)
    while current is not None:
        ordered.append(current)
        current = successor.get(current.decision_id)
    if len(ordered) != len(unique):
        raise ReviewOrderError("the decision log has a cycle")
    return ordered


def log_head(decisions: Sequence[ReviewDecision]) -> str | None:
    """The key of the last decision of a complete log, or None for an empty log."""
    ordered = decision_order(decisions)
    return ordered[-1].decision_id if ordered else None


def apply_decisions(
    decisions: Iterable[ReviewDecision],
    guard: Guard | None = None,
    initial: Mapping[str, StatementState] | None = None,
) -> ReviewOutcome:
    """Order a complete log causally, then replay it; see `replay`."""
    return replay(decision_order(decisions), guard, initial)


def replay(
    ordered: Iterable[ReviewDecision],
    guard: Guard | None = None,
    initial: Mapping[str, StatementState] | None = None,
) -> ReviewOutcome:
    """Apply each decision whose transition and guard hold; refuse the others with a reason.

    ``ordered`` is already in causal order. ``initial`` holds states that no decision of this
    log set, such as a mapping identity that an accepted mapping review already established.
    """
    outcome = ReviewOutcome(states=dict(initial or {}))
    for row in ordered:
        reason = _transition_problem(row, outcome) or (guard and guard(row, outcome.states))
        if reason:
            outcome.refused.append((row, reason))
            continue
        outcome.states[row.target] = _TRANSITIONS[row.verdict][1]
        outcome.applied.append(row)
    return outcome


def read_statement_decisions(store: ReviewStore) -> list[ReviewDecision]:
    raw = store.read(STATEMENT_DECISIONS_NAME)
    return [] if raw is None else _ADAPTER.validate_json(raw)


def save_statement_decision(store: ReviewStore, decision: ReviewDecision) -> None:
    """Append one decision that follows the recorded head and still replays.

    Hold the store's lock around it. A decision written against an older head is refused, so a
    stale writer retries from the new head instead of forking the log.
    """
    recorded = read_statement_decisions(store)
    if any(row.decision_id == decision.decision_id for row in recorded):
        raise ValueError("this decision is already recorded")
    if decision.previous != log_head(recorded):
        raise ValueError("the decision does not follow the recorded head")
    outcome = apply_decisions([*recorded, decision])
    if outcome.refused:
        row, reason = outcome.refused[0]
        raise ValueError(f"decision on {row.target} cannot apply: {reason}")
    text = _ADAPTER.dump_json(outcome.applied, indent=2).decode("ascii")
    store.write(STATEMENT_DECISIONS_NAME, text + "\n")


def _transition_problem(row: ReviewDecision, outcome: ReviewOutcome) -> str | None:
    before, _ = _TRANSITIONS[row.verdict]
    current = outcome.state(row.target)
    if current != before:
        return f"the target is {current} and cannot become {row.verdict}"
    if row.verdict != "superseded":
        return None
    if is_identity(row.target):
        return "an identity cannot be superseded"
    if row.superseded_by is None or outcome.state(row.superseded_by) != "accepted":
        return "the replacement statement is not accepted"
    return None
