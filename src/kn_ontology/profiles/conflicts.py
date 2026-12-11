"""Conflict findings between active statements of an exclusive property.

Two statements conflict only when the profile declares their property exclusive, both are active
(proposed or accepted), their subjects are one object or one accepted identity, their values
differ, and both their scopes and effective intervals overlap. Scopes overlap unless the two
statements give different values for one scope qualifier; a statement without that qualifier
holds in every scope. Values compare exactly: an object through its accepted identity, a quantity
in the property's base unit, and a time as an instant. Event and recording times never matter.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from itertools import combinations

from kn_ontology.contracts.profiles import DomainProfile, LiteralRange
from kn_ontology.contracts.statement_set import ConflictFinding, conflict_id
from kn_ontology.contracts.statements import LiteralValue, Statement
from kn_ontology.profiles.values import Comparable, comparable, overlaps

ACTIVE_STATES: frozenset[str] = frozenset({"proposed", "accepted"})


def find_conflicts(
    profile: DomainProfile,
    statements: Iterable[Statement],
    states: Mapping[str, str],
    groups: Mapping[str, str],
) -> list[ConflictFinding]:
    """Every conflicting pair, sorted by conflict ID."""
    scopes = sorted(row.name for row in profile.qualifiers if row.scope)
    buckets: dict[tuple[str, str], list[Statement]] = defaultdict(list)
    for row in statements:
        prop = profile.find_property(row.property)
        if prop is not None and prop.exclusive and states.get(row.statement_id) in ACTIVE_STATES:
            buckets[(row.property, groups.get(row.subject, row.subject))].append(row)
    found: list[ConflictFinding] = []
    for (name, subject), rows in buckets.items():
        ordered = sorted(rows, key=lambda row: row.statement_id)
        for first, second in combinations(ordered, 2):
            if _conflict(profile, first, second, scopes, groups):
                pair = [first.statement_id, second.statement_id]
                found.append(
                    ConflictFinding(
                        conflict_id=conflict_id(pair),
                        property=name,
                        subject=subject,
                        statements=pair,
                    )
                )
    return sorted(found, key=lambda row: row.conflict_id)


def _conflict(
    profile: DomainProfile,
    first: Statement,
    second: Statement,
    scopes: list[str],
    groups: Mapping[str, str],
) -> bool:
    if _value(profile, first, groups) == _value(profile, second, groups):
        return False
    for name in scopes:
        mine, theirs = first.qualifier(name), second.qualifier(name)
        if mine is not None and theirs is not None and mine != theirs:
            return False
    return overlaps(first.effective, second.effective)


def _value(profile: DomainProfile, row: Statement, groups: Mapping[str, str]) -> Comparable:
    value = row.value
    if not isinstance(value, LiteralValue):
        return "object", groups.get(value.object_id, value.object_id)
    prop = profile.find_property(row.property)
    if prop is None or not isinstance(prop.range, LiteralRange):
        raise ValueError(f"statement {row.statement_id} was not validated against the profile")
    return comparable(value, prop.range)
