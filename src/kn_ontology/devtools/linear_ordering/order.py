"""Compare reading orders using supported precedence and eligible mentions."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from kn_ontology.contracts.ontology import BookOntology, Relationship
from kn_ontology.devtools.linear_ordering.mentions import Mention, scan_mentions
from kn_ontology.port import EvidenceSource

ConstraintStatus = Literal["satisfied", "reversed", "missing-first-mention"]


@dataclass(frozen=True, slots=True)
class Reading:
    units: tuple[str, ...]
    links: dict[str, Mention]
    constraints: dict[str, ConstraintStatus]


@dataclass(frozen=True, slots=True)
class Comparison:
    concept_keys: dict[str, str]
    relationships: tuple[Relationship, ...]
    source_order: Reading
    relation_aware: Reading
    blocked_units: dict[str, tuple[str, ...]]
    cycle_relationship_ids: tuple[str, ...]
    excluded_mentions: tuple[Mention, ...]


def compare(source: EvidenceSource, ontology: BookOntology) -> Comparison:
    """Treat each body document as an indivisible reading unit."""
    docs = tuple(doc for doc in source.docs if doc.role == "body")
    mentions = scan_mentions(docs, ontology)
    introductions = {
        unit: tuple(dict.fromkeys(m.candidates[0] for m in rows if m.status == "eligible"))
        for unit, rows in mentions.items()
    }
    relationships = tuple(
        sorted(
            (
                row
                for row in ontology.relationships
                if row.basis == "asserted" and row.kind in ("broader", "part-of")
            ),
            key=lambda row: row.relationship_id,
        )
    )
    order, blocked = _propose(introductions, relationships)
    return Comparison(
        concept_keys={
            row.concept_id: row.key for row in sorted(ontology.concepts, key=lambda c: c.key)
        },
        relationships=relationships,
        source_order=_reading(tuple(mentions), mentions, relationships),
        relation_aware=_reading(order, mentions, relationships),
        blocked_units=blocked,
        cycle_relationship_ids=_cycles(relationships),
        excluded_mentions=tuple(
            row for rows in mentions.values() for row in rows if row.status != "eligible"
        ),
    )


def _propose(
    introductions: dict[str, tuple[str, ...]],
    relationships: tuple[Relationship, ...],
) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    present = {cid for concepts in introductions.values() for cid in concepts}
    required: dict[str, list[Relationship]] = defaultdict(list)
    for row in relationships:
        if row.object in present:
            required[row.subject].append(row)

    seen: set[str] = set()
    order: list[str] = []
    pending = list(introductions)
    while pending:
        blocked: dict[str, tuple[str, ...]] = {}
        for unit in pending:
            missing = _blockers(introductions[unit], seen, required)
            if not missing:
                break
            blocked[unit] = missing
        else:
            # Keep the remaining units in source order and score their violations explicitly.
            return tuple(order + pending), blocked
        pending.remove(unit)
        order.append(unit)
        seen.update(introductions[unit])
    return tuple(order), {}


def _blockers(
    introductions: tuple[str, ...], seen: set[str], required: dict[str, list[Relationship]]
) -> tuple[str, ...]:
    earlier = seen.copy()
    missing: list[str] = []
    for concept in introductions:
        if concept not in earlier:
            missing.extend(
                row.relationship_id
                for row in required.get(concept, ())
                if row.object not in earlier
            )
            earlier.add(concept)
    return tuple(missing)


def _reading(
    units: tuple[str, ...],
    mentions: dict[str, tuple[Mention, ...]],
    relationships: tuple[Relationship, ...],
) -> Reading:
    links: dict[str, Mention] = {}
    for unit in units:
        for mention in mentions[unit]:
            if mention.status == "eligible":
                links.setdefault(mention.candidates[0], mention)
    position = {concept: index for index, concept in enumerate(links)}
    return Reading(
        units, links, {row.relationship_id: _constraint(row, position) for row in relationships}
    )


def _constraint(row: Relationship, position: dict[str, int]) -> ConstraintStatus:
    if row.subject not in position or row.object not in position:
        return "missing-first-mention"
    return "satisfied" if position[row.object] < position[row.subject] else "reversed"


def _cycles(relationships: tuple[Relationship, ...]) -> tuple[str, ...]:
    successors: dict[str, set[str]] = defaultdict(set)
    for row in relationships:
        successors[row.object].add(row.subject)
    return tuple(
        row.relationship_id
        for row in relationships
        if _reaches(successors, start=row.subject, target=row.object)
    )


def _reaches(successors: dict[str, set[str]], *, start: str, target: str) -> bool:
    visited = {start}
    pending = [start]
    while pending:
        following = successors.get(pending.pop(), set()) - visited
        if target in following:
            return True
        visited.update(following)
        pending.extend(following)
    return False
