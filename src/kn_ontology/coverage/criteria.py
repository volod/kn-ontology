"""Evaluate each typed coverage criterion against admitted evidence."""

from collections.abc import Iterable
from dataclasses import dataclass

from kn_ontology.contracts.anchors import EvidenceReference
from kn_ontology.contracts.coverage import (
    ConceptRule,
    Expectation,
    IdentityRule,
    PassageRule,
    RelationRule,
    Status,
)
from kn_ontology.contracts.profiles import DomainProfile, LiteralRange
from kn_ontology.contracts.statement_set import ConflictFinding, ReviewedStatement
from kn_ontology.contracts.statements import LiteralValue, ObjectValue, Statement
from kn_ontology.maps.scope import ScopedInputs
from kn_ontology.passages.search import PassageIndex
from kn_ontology.profiles.values import ValueProblem, check_literal, comparable

_NEARBY_LIMIT = 3


@dataclass(frozen=True, slots=True)
class Observation:
    status: Status | None
    reason: str
    refs: tuple[EvidenceReference, ...] = ()
    record_ids: tuple[str, ...] = ()


@dataclass(slots=True)
class CoverageEvidence:
    scope: ScopedInputs
    index: PassageIndex
    passage_count: int
    domain: DomainProfile
    claims: dict[tuple[str, str], list[ReviewedStatement]]
    conflicts: list[ConflictFinding]

    def object_refs(self, objects: Iterable[str]) -> tuple[EvidenceReference, ...]:
        return tuple(
            ref
            for key in objects
            if key in self.scope.objects
            for ref in self.scope.objects[key].evidence
        )

    def observe(self, expectation: Expectation) -> Observation:
        rule = expectation.criterion
        if isinstance(rule, PassageRule):
            return self.passage(rule)
        if isinstance(rule, ConceptRule):
            refs = self.object_refs((rule.object_id,))
            if refs:
                return Observation("covered", "The named object has admitted evidence.", refs)
            return Observation(None, "The named object has no admitted evidence.")
        if isinstance(rule, IdentityRule):
            return self.identity(rule)
        return self.relation(rule)

    def passage(self, rule: PassageRule) -> Observation:
        hits = self.index.search(rule.query, limit=self.passage_count).hits
        exact = tuple(hit.passage.reference for hit in hits if hit.text_phrase)[:_NEARBY_LIMIT]
        if exact:
            return Observation("covered", "The phrase appears in admitted source text.", exact)
        if hits:
            refs = tuple(hit.passage.reference for hit in hits[:_NEARBY_LIMIT])
            return Observation("weak", "Only term or alias matches were found.", refs)
        return Observation(None, "No admitted passage matched the search terms.")

    def identity(self, rule: IdentityRule) -> Observation:
        refs = self.object_refs(rule.members)
        groups = {self.scope.concept(key) for key in rule.members}
        if len(groups) == 1:
            return Observation(
                "covered", "An accepted identity joins the named members.", refs, tuple(groups)
            )
        if refs:
            proposals = tuple(
                key
                for key, row in sorted(self.scope.identities.items())
                if row.state == "proposed" and set(rule.members) <= set(row.identity.members)
            )
            return Observation(
                "unresolved-identity",
                "No admitted accepted identity joins the named members.",
                refs,
                proposals,
            )
        return Observation(
            "unresolved-identity", "No admitted evidence establishes the named identity."
        )

    def relation(self, rule: RelationRule) -> Observation:
        subject = self.scope.concept(rule.subject)
        candidates = {
            row.statement.statement_id: row for row in self.claims.get((subject, rule.property), ())
        }
        matching = {
            key
            for key, row in candidates.items()
            if self.matches(rule, row.statement) and _has_qualifiers(rule, row.statement)
        }
        disputed = self.disputes(matching, candidates)
        if disputed:
            return _claims(
                "conflicting",
                "Admitted active statements disagree in overlapping scope.",
                candidates,
                disputed,
            )
        accepted = {key for key in matching if candidates[key].state == "accepted"}
        if accepted:
            return _claims(
                "covered",
                "An admitted accepted statement satisfies the criterion.",
                candidates,
                accepted,
            )
        if matching:
            return _claims("weak", "Matching statements are still proposed.", candidates, matching)
        objects = [rule.subject]
        if isinstance(rule.value, ObjectValue):
            objects.append(rule.value.object_id)
        return Observation(
            None, "No admitted active statement satisfies the criterion.", self.object_refs(objects)
        )

    def disputes(self, matching: set[str], candidates: dict[str, ReviewedStatement]) -> set[str]:
        return {
            key
            for pair in self.conflicts
            if matching.intersection(pair.statements) and set(pair.statements) <= candidates.keys()
            for key in pair.statements
        }

    def matches(self, rule: RelationRule, statement: Statement) -> bool:
        wanted, found = rule.value, statement.value
        if wanted is None:
            return True
        if isinstance(wanted, ObjectValue) and isinstance(found, ObjectValue):
            return self.scope.concept(wanted.object_id) == self.scope.concept(found.object_id)
        prop = self.domain.find_property(rule.property)
        if (
            prop is not None
            and isinstance(prop.range, LiteralRange)
            and isinstance(wanted, LiteralValue)
            and isinstance(found, LiteralValue)
        ):
            return comparable(wanted, prop.range) == comparable(found, prop.range)
        return False


def _has_qualifiers(rule: RelationRule, statement: Statement) -> bool:
    return all(statement.qualifier(item.name) == item.value for item in rule.qualifiers)


def _claims(
    status: Status, reason: str, candidates: dict[str, ReviewedStatement], keys: set[str]
) -> Observation:
    ordered = tuple(sorted(keys))
    refs = tuple(ref for key in ordered for ref in candidates[key].statement.evidence)
    return Observation(status, reason, refs, ordered)


def validate_rule(expectation: Expectation, domain: DomainProfile) -> None:
    rule = expectation.criterion
    if not isinstance(rule, RelationRule):
        return
    prop = domain.find_property(rule.property)
    if prop is None:
        raise ValueError(f"unknown criterion property: {rule.property}")
    if not {row.name for row in rule.qualifiers} <= set(prop.qualifiers):
        raise ValueError(f"undeclared criterion qualifier: {rule.property}")
    value = rule.value
    if value is None:
        return
    if isinstance(value, ObjectValue) and prop.range.kind == "object":
        return
    if isinstance(value, LiteralValue) and isinstance(prop.range, LiteralRange):
        try:
            check_literal(value, prop.range)
        except ValueProblem as exc:
            raise ValueError(f"invalid criterion value for {rule.property}: {exc.detail}") from exc
        return
    raise ValueError(f"criterion value has the wrong kind for {rule.property}")
