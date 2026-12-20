"""The reviewed statements of one profile: objects, identities, decisions, and conflicts.

A **review decision** records who decided what about a statement or an identity proposal, when,
and why, and names the decision recorded just before it: the log's causal order never depends on
a timestamp tie or a key value. A **reviewed statement** keeps its full evidence and provenance with its state and the
decisions that set it, also once it is rejected or superseded. An **identity** groups producer
objects through an accepted ``exactMatch`` mapping to one pinned reference concept or an
accepted review proposal; every member keeps its own object record and evidence. A **conflict**
pairs active statements with different values of an exclusive property whose subjects are the
same identity and whose scopes and effective intervals overlap.
"""

from collections.abc import Iterable
from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import ArtifactContract, StrictRow
from kn_ontology.contracts.profiles import NAME_PATTERN, ConceptRef, ProfileRef
from kn_ontology.contracts.snapshot import LOGICAL_ID_PATTERN
from kn_ontology.contracts.statements import (
    STATEMENT_ID_PATTERN,
    ProducerObject,
    Statement,
    instant,
    when,
)
from kn_ontology.keys import KEYS, issue, key_pattern

STATEMENTS_SCHEMA_ID: Literal["kn-ontology.statements"] = "kn-ontology.statements"
STATEMENTS_SCHEMA_VERSION: Literal["2.0.0"] = "2.0.0"
IDENTITY_ID_PATTERN = key_pattern("idn")
DECISION_ID_PATTERN = key_pattern("dec")
CONFLICT_ID_PATTERN = key_pattern("cf")
TARGET_PATTERN = key_pattern("st", "idn")

Verdict = Literal["accepted", "rejected", "superseded"]
StatementState = Literal["proposed", "accepted", "rejected", "superseded"]
IdentityState = Literal["proposed", "accepted", "rejected"]
IdentityBasis = Literal["mapping", "review"]


class ReviewDecision(StrictRow):
    """One explicit verdict on a statement or identity proposal, with its provenance."""

    decision_id: str = Field(pattern=DECISION_ID_PATTERN)
    target: str = Field(pattern=TARGET_PATTERN)
    verdict: Verdict
    superseded_by: str | None = Field(default=None, pattern=STATEMENT_ID_PATTERN)
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    decided_at: str
    previous: str | None = Field(default=None, pattern=DECISION_ID_PATTERN)

    @model_validator(mode="after")
    def _check_decision(self) -> Self:
        instant(self.decided_at)
        if (self.verdict == "superseded") != (self.superseded_by is not None):
            raise ValueError("a supersession, and only a supersession, names its replacement")
        if self.superseded_by == self.target:
            raise ValueError("a statement cannot supersede itself")
        if self.decision_id != decision_id(self.model_dump(mode="json")):
            raise ValueError("decision ID does not match its content")
        return self


def decision_id(fields: dict[str, object]) -> str:
    """Recipe `dec`: the verdict, its provenance, and its causal predecessor."""
    return issue(
        "dec",
        {
            **{name: fields.get(name) for name in ("target", "verdict", "superseded_by")},
            "reviewer": fields["reviewer"],
            "reason": fields["reason"],
            "decided_at": when(str(fields["decided_at"])),
            "previous": fields.get("previous"),
        },
    )


def make_decision(
    target: str,
    verdict: Verdict,
    *,
    reviewer: str,
    reason: str,
    decided_at: str,
    superseded_by: str | None = None,
    previous: str | None = None,
) -> ReviewDecision:
    """A decision with its derived ID, recorded after the decision ``previous``."""
    fields: dict[str, object] = {
        "target": target,
        "verdict": verdict,
        "superseded_by": superseded_by,
        "reviewer": reviewer,
        "reason": reason,
        "decided_at": decided_at,
        "previous": previous,
    }
    return ReviewDecision.model_validate({**fields, "decision_id": decision_id(fields)})


class IdentityProposal(StrictRow):
    """Distinct objects proposed as one identity, by mapping or for explicit review."""

    identity_id: str = Field(pattern=IDENTITY_ID_PATTERN)
    label: str = Field(min_length=1)
    basis: IdentityBasis
    members: list[str] = Field(min_length=2)
    reference: ConceptRef | None = None

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        if self.members != sorted(set(self.members)):
            raise ValueError("identity members must be distinct and sorted")
        if (self.basis == "mapping") != (self.reference is not None):
            raise ValueError("a mapping identity, and only one, names its reference concept")
        if self.identity_id != identity_id(self.model_dump(mode="json")):
            raise ValueError("identity ID does not match its content")
        return self


def identity_id(fields: dict[str, object]) -> str:
    """Recipe `idn`: the label, basis, member set, and any reference concept."""
    names = ("label", "basis", "members", "reference")
    return issue("idn", {name: fields.get(name) for name in names})


def is_identity(key: str) -> bool:
    """Whether a decision target is an identity proposal rather than a statement."""
    return KEYS.kind(key).label == "idn"


def make_identity(
    label: str, members: Iterable[str], *, reference: ConceptRef | None = None
) -> IdentityProposal:
    """An identity proposal: by mapping when it names a reference concept, else for review."""
    fields: dict[str, object] = {
        "label": label,
        "basis": "review" if reference is None else "mapping",
        "members": sorted(set(members)),
        "reference": None if reference is None else reference.model_dump(mode="json"),
    }
    return IdentityProposal.model_validate({**fields, "identity_id": identity_id(fields)})


class ReviewedStatement(StrictRow):
    """A statement with its review state and the decisions, in order, that set it."""

    statement: Statement
    state: StatementState
    decisions: list[str] = Field(default_factory=list)
    superseded_by: str | None = Field(default=None, pattern=STATEMENT_ID_PATTERN)


class ReviewedIdentity(StrictRow):
    identity: IdentityProposal
    state: IdentityState
    decisions: list[str] = Field(default_factory=list)


class ConflictFinding(StrictRow):
    """Two active statements whose exclusive values differ where they both hold."""

    conflict_id: str = Field(pattern=CONFLICT_ID_PATTERN)
    property: str = Field(pattern=NAME_PATTERN)
    subject: str = Field(pattern=rf"{LOGICAL_ID_PATTERN}|{IDENTITY_ID_PATTERN}")
    statements: list[str] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def _check_pair(self) -> Self:
        if self.statements != sorted(set(self.statements)):
            raise ValueError("a conflict pairs two distinct statements in sorted order")
        if self.conflict_id != conflict_id(self.statements):
            raise ValueError("conflict ID does not match its statements")
        return self


def conflict_id(statements: list[str]) -> str:
    """Recipe `cf`: the set of the two conflicting statements."""
    return issue("cf", {"statements": statements})


class StatementSet(ArtifactContract):
    """Every admitted object and statement of one profile, with review and conflict state."""

    schema_id: Literal["kn-ontology.statements"] = STATEMENTS_SCHEMA_ID
    schema_version: Literal["2.0.0"] = STATEMENTS_SCHEMA_VERSION
    kind: Literal["statement-set"] = "statement-set"
    profile: ProfileRef
    objects: list[ProducerObject]
    statements: list[ReviewedStatement]
    identities: list[ReviewedIdentity]
    decisions: list[ReviewDecision]
    conflicts: list[ConflictFinding]

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        objects = _sorted_keys("object", [row.object_id for row in self.objects])
        statements = _sorted_keys(
            "statement", [row.statement.statement_id for row in self.statements]
        )
        identities = _sorted_keys("identity", [row.identity.identity_id for row in self.identities])
        decisions = {row.decision_id: row.target for row in self.decisions}
        _sorted_keys("conflict", [row.conflict_id for row in self.conflicts])
        for row in self.statements:
            self._check_statement(row, objects, decisions)
        for found in self.identities:
            if not set(found.identity.members) <= objects:
                raise ValueError("an identity names an object outside its set")
            _check_decided(found.decisions, decisions, found.identity.identity_id)
        if not set(decisions.values()) <= statements | identities:
            raise ValueError("a decision names a target outside its set")
        if any(not set(row.statements) <= statements for row in self.conflicts):
            raise ValueError("a conflict names a statement outside its set")
        return self

    def _check_statement(
        self, row: ReviewedStatement, objects: set[str], decisions: dict[str, str]
    ) -> None:
        body = row.statement
        if body.profile != self.profile:
            raise ValueError("a statement follows another profile than its set")
        named = [body.subject, getattr(body.value, "object_id", body.subject)]
        if not set(named) <= objects:
            raise ValueError("a statement names an object outside its set")
        _check_decided(row.decisions, decisions, body.statement_id)


def _sorted_keys(what: str, keys: list[str]) -> set[str]:
    if keys != sorted(set(keys)):
        raise ValueError(f"{what} IDs must be unique and sorted")
    return set(keys)


def _check_decided(applied: list[str], decisions: dict[str, str], target: str) -> None:
    if any(decisions.get(key) != target for key in applied):
        raise ValueError("a reviewed row cites a decision about another target")
