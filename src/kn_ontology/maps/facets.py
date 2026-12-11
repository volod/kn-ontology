"""Count and filter statements on the facet fields declared by their pinned profile."""

import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence

from kn_ontology.contracts.knowledge_map import FacetCount
from kn_ontology.contracts.profiles import DomainProfile
from kn_ontology.contracts.statement_set import ReviewedStatement
from kn_ontology.contracts.statements import LiteralValue, Statement


def facet_selections(
    profile: DomainProfile, selections: Mapping[str, Collection[str]] | None
) -> tuple[set[str], dict[str, frozenset[str]]]:
    declared = set(profile.facets)
    keys = {f"property:{row.name}" for row in profile.properties if row.name in declared}
    keys.update(f"qualifier:{row.name}" for row in profile.qualifiers if row.name in declared)
    filters = {}
    for key, values in (selections or {}).items():
        if key not in keys:
            raise ValueError(f"undeclared map facet: {key}")
        if isinstance(values, str):
            raise ValueError(f"map facet {key} needs a collection of values")
        filters[key] = frozenset(values)
    return keys, filters


def matching_claims(
    claims: Sequence[ReviewedStatement],
    keys: set[str],
    filters: Mapping[str, frozenset[str]],
    groups: Mapping[str, str],
) -> tuple[list[ReviewedStatement], tuple[FacetCount, ...]]:
    matches = []
    counts: Counter[tuple[str, str]] = Counter()
    for row in claims:
        values = _values(row.statement, keys, groups)
        if not all(values.get(key) in wanted for key, wanted in filters.items()):
            continue
        matches.append(row)
        if row.state == "accepted":
            counts.update(values.items())
    return matches, tuple(
        FacetCount(facet=key, value=value, count=count)
        for (key, value), count in sorted(counts.items())
    )


def literal_label(value: LiteralValue) -> str:
    label = value.value if isinstance(value.value, str) else json.dumps(value.value)
    return f"{label} {value.unit}" if value.unit is not None else label


def _values(statement: Statement, keys: set[str], groups: Mapping[str, str]) -> dict[str, str]:
    values = {
        f"qualifier:{item.name}": item.value
        for item in statement.qualifiers
        if f"qualifier:{item.name}" in keys
    }
    key = f"property:{statement.property}"
    if key in keys:
        value = statement.value
        values[key] = (
            literal_label(value)
            if isinstance(value, LiteralValue)
            else groups.get(value.object_id, value.object_id)
        )
    return values
