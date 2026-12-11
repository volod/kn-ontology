"""Build the reviewed statement set of one profile and the diagnostics the producer keeps.

`build_statement_set` validates objects and statements with the profile's validator, derives
mapping identities and admits review proposals, replays the recorded decisions, groups objects by
accepted identity, and reports conflicts and leads. The record holds every admitted object and
statement, whatever its review state, with its full evidence and the decisions that set it.
Diagnostics hold refused inputs, refused or orphaned decisions, and reviewable leads. Input order
and repeats change neither output.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.profile_diagnostics import ProfileDiagnostic, profile_diagnostic
from kn_ontology.contracts.profiles import DomainProfile
from kn_ontology.contracts.statement_set import (
    IDENTITY_PREFIX,
    IdentityProposal,
    IdentityState,
    ReviewDecision,
    ReviewedIdentity,
    ReviewedStatement,
    StatementSet,
    StatementState,
)
from kn_ontology.contracts.statements import Statement
from kn_ontology.profiles.conflicts import find_conflicts
from kn_ontology.profiles.identity import (
    IdentityInput,
    accept_disjoint,
    accepted_groups,
    mapping_identities,
    reviewed_identities,
    shared_label_leads,
)
from kn_ontology.profiles.review import Guard, ReviewOutcome, apply_decisions
from kn_ontology.profiles.validate import ObjectInput, ProfileValidator, StatementInput
from kn_ontology.taxonomy.input import Scheme


@dataclass(frozen=True, slots=True)
class StatementReport:
    """The shareable statement set and the diagnostics the producer keeps beside it."""

    record: StatementSet
    diagnostics: list[ProfileDiagnostic]


def build_statement_set(
    profile: DomainProfile,
    objects: Iterable[ObjectInput],
    statements: Iterable[StatementInput],
    *,
    identities: Iterable[IdentityInput] = (),
    decisions: Iterable[ReviewDecision] = (),
    schemes: Sequence[Scheme] = (),
) -> StatementReport:
    """Validate, review, group, and compare one profile's inputs."""
    validator = ProfileValidator(profile, schemes)
    admitted = validator.objects(objects)
    claims = validator.statements(statements, admitted.rows)
    mapped, mapping_leads = mapping_identities(admitted.rows)
    reviewed, review_diagnostics = reviewed_identities(identities, admitted.rows)
    proposals = {**reviewed, **mapped}
    initial, overlap_leads = accept_disjoint(mapped)
    targets = set(claims.rows) | set(proposals)
    recorded = list(decisions)
    known = [row for row in recorded if row.target in targets]
    orphans = [
        profile_diagnostic(row.decision_id, "unknown-target", f"{row.target} is not admitted")
        for row in recorded
        if row.target not in targets
    ]
    outcome = apply_decisions(known, _guard(claims.rows, proposals), initial)
    refused = [
        profile_diagnostic(row.decision_id, "invalid-decision", reason)
        for row, reason in outcome.refused
    ]
    groups = accepted_groups(proposals, outcome.states)
    states = {key: outcome.state(key) for key in claims.rows}
    record = StatementSet(
        profile=validator.ref,
        objects=[admitted.rows[key] for key in sorted(admitted.rows)],
        statements=[_reviewed(claims.rows[key], outcome) for key in sorted(claims.rows)],
        identities=[
            ReviewedIdentity(
                identity=proposals[key],
                state=_identity_state(outcome.state(key)),
                decisions=outcome.decisions_of(key),
            )
            for key in sorted(proposals)
        ],
        decisions=outcome.applied,
        conflicts=find_conflicts(profile, claims.rows.values(), states, groups),
    )
    diagnostics = [
        *admitted.diagnostics,
        *claims.diagnostics,
        *mapping_leads,
        *review_diagnostics,
        *overlap_leads,
        *orphans,
        *refused,
        *shared_label_leads(admitted.rows, groups),
    ]
    return StatementReport(record, _distinct(diagnostics))


def accepted_statements(record: StatementSet) -> list[Statement]:
    """The accepted view: statements a decision accepted and nothing superseded."""
    return [row.statement for row in record.statements if row.state == "accepted"]


def statement_set_bytes(record: StatementSet) -> bytes:
    return json_bytes(record.model_dump(mode="json"))


def diagnostics_bytes(diagnostics: Sequence[ProfileDiagnostic]) -> bytes:
    return json_bytes([row.model_dump(mode="json") for row in diagnostics])


def _reviewed(statement: Statement, outcome: ReviewOutcome) -> ReviewedStatement:
    key = statement.statement_id
    return ReviewedStatement(
        statement=statement,
        state=outcome.state(key),
        decisions=outcome.decisions_of(key),
        superseded_by=outcome.replacement(key),
    )


def _guard(statements: Mapping[str, Statement], proposals: Mapping[str, IdentityProposal]) -> Guard:
    """Refuses an identity that overlaps an accepted one and a mismatched supersession."""

    def check(decision: ReviewDecision, states: Mapping[str, StatementState]) -> str | None:
        groups = accepted_groups(proposals, states)
        if decision.target.startswith(IDENTITY_PREFIX):
            members = proposals[decision.target].members
            if decision.verdict == "accepted" and any(key in groups for key in members):
                return "a member already belongs to an accepted identity"
            return None
        if decision.verdict != "superseded":
            return None
        return _replacement_problem(decision, statements, groups)

    return check


def _replacement_problem(
    decision: ReviewDecision, statements: Mapping[str, Statement], groups: Mapping[str, str]
) -> str | None:
    replacement = statements.get(decision.superseded_by or "")
    if replacement is None:
        return "the replacement statement is not admitted"
    old = statements[decision.target]
    same_subject = groups.get(old.subject, old.subject) == groups.get(
        replacement.subject, replacement.subject
    )
    if old.property != replacement.property or not same_subject:
        return "a replacement states the same property of the same subject"
    return None


def _identity_state(state: StatementState) -> IdentityState:
    if state == "superseded":
        raise ValueError("an identity cannot be superseded")
    return state


def _distinct(rows: Iterable[ProfileDiagnostic]) -> list[ProfileDiagnostic]:
    unique = {(row.target_id, row.code, row.detail): row for row in rows}
    return [unique[key] for key in sorted(unique)]
