"""Explicit review of statements and identity proposals through the producer's review store.

Every input starts ``proposed``; only a recorded decision changes its state. A proposal becomes
``accepted`` or ``rejected``. An accepted statement can later become ``superseded`` by another
accepted statement, which the decision names. Rejected and superseded rows are final, and they
keep their evidence. Decisions apply in the order of their ``decided_at`` instant, then their ID,
so a log replays to the same states whatever order it was read in.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from pydantic import TypeAdapter

from kn_ontology.contracts.statement_set import IDENTITY_PREFIX, ReviewDecision, StatementState
from kn_ontology.contracts.statements import instant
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


def decision_order(decisions: Iterable[ReviewDecision]) -> list[ReviewDecision]:
    """Distinct decisions in the order they apply."""
    unique = {row.decision_id: row for row in decisions}
    return sorted(unique.values(), key=lambda row: (instant(row.decided_at), row.decision_id))


def apply_decisions(
    decisions: Iterable[ReviewDecision],
    guard: Guard | None = None,
    initial: Mapping[str, StatementState] | None = None,
) -> ReviewOutcome:
    """Apply each decision whose transition and guard hold; refuse the others with a reason.

    ``initial`` holds states that no decision of this log set, such as a mapping identity that
    an accepted mapping review already established.
    """
    outcome = ReviewOutcome(states=dict(initial or {}))
    for row in decision_order(decisions):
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
    """Record one decision if the log still replays with it. Hold the store's lock around it."""
    recorded = read_statement_decisions(store)
    if any(row.decision_id == decision.decision_id for row in recorded):
        raise ValueError("this decision is already recorded")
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
    if row.target.startswith(IDENTITY_PREFIX):
        return "an identity cannot be superseded"
    if row.superseded_by is None or outcome.state(row.superseded_by) != "accepted":
        return "the replacement statement is not accepted"
    return None
