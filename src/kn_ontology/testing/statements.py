"""Planted objects, statements, identity proposals, and decisions with expected outcomes.

`PlantedInputs` holds one profile's inputs by name and what each must become: a review state
(``proposed``, ``accepted``, ``rejected``, ``superseded``) or the code of the diagnostic that
refuses it. ``conflicts`` lists the statement pairs that must conflict, and ``findings`` the
``(code, target)`` diagnostics that must be reported beside them. Evidence references cite the planted anchor
sources, so each one resolves against a store that published them.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from kn_ontology.contracts.anchors import EvidenceReference, payload_id
from kn_ontology.contracts.profiles import DomainProfile, profile_ref
from kn_ontology.contracts.statement_set import (
    IdentityProposal,
    ReviewDecision,
    Verdict,
    make_decision,
)
from kn_ontology.contracts.statements import (
    LiteralValue,
    ObjectMapping,
    ObjectValue,
    ProducerObject,
    Provenance,
    Qualifier,
    Statement,
    StatementBody,
    TimeInterval,
    make_statement,
    sorted_evidence,
)
from kn_ontology.contracts.taxonomy import MappingKind
from kn_ontology.profiles.review import DecisionLog

ValueInput = ObjectValue | LiteralValue


@dataclass(frozen=True)
class PlantedInputs:
    profile: DomainProfile
    objects: Sequence[ProducerObject | dict[str, object]]
    statements: dict[str, Statement | dict[str, object]]
    identities: dict[str, IdentityProposal] = field(default_factory=dict)
    decisions: list[ReviewDecision] = field(default_factory=list)
    expected: dict[str, str] = field(default_factory=dict)
    conflicts: list[tuple[str, str]] = field(default_factory=list)
    findings: list[tuple[str, str]] = field(default_factory=list)

    def key(self, name: str) -> str:
        """The statement or identity ID of a named input."""
        found = self.statements.get(name) or self.identities.get(name)
        if isinstance(found, Statement):
            return found.statement_id
        if isinstance(found, IdentityProposal):
            return found.identity_id
        if found is None:
            raise KeyError(name)
        return payload_id(found)


def producer_object(
    object_id: str,
    kind: str,
    label: str,
    evidence: Sequence[EvidenceReference] = (),
    mappings: Sequence[tuple[str, str, MappingKind, str]] = (),
) -> ProducerObject:
    return ProducerObject.model_validate(
        {
            "object_id": object_id,
            "type": kind,
            "label": label,
            "evidence": [row.model_dump(mode="json") for row in evidence],
            "mappings": [
                ObjectMapping.model_validate(
                    {"scheme_id": scheme, "reference_id": ref, "kind": how, "state": state}
                ).model_dump(mode="json")
                for scheme, ref, how, state in mappings
            ],
        }
    )


def obj(object_id: str) -> ObjectValue:
    return ObjectValue(kind="object", object_id=object_id)


def lit(value: str | bool | int | float, unit: str | None = None) -> LiteralValue:
    return LiteralValue(kind="literal", value=value, unit=unit)


@dataclass(frozen=True)
class Claim:
    """What one planted statement says, before it is bound to a profile."""

    subject: str
    property: str
    value: ValueInput
    evidence: Sequence[EvidenceReference]
    qualifiers: Mapping[str, str] = field(default_factory=dict)
    effective: tuple[str | None, str | None] | None = None
    method: str = "extraction"
    agent: str | None = None
    event_time: tuple[str | None, str | None] | None = None


def bind(profile: DomainProfile, producer: str, claim: Claim) -> Statement:
    """The claim as a statement of ``profile`` with its derived ID."""
    body = StatementBody(
        profile=profile_ref(profile),
        subject=claim.subject,
        property=claim.property,
        value=claim.value,
        qualifiers=[Qualifier(name=k, value=v) for k, v in sorted(claim.qualifiers.items())],
        effective=_interval(claim.effective),
        event_time=_interval(claim.event_time),
        evidence=sorted_evidence(list(claim.evidence)),
        provenance=Provenance(producer=producer, method=claim.method, agent=claim.agent),
    )
    return make_statement(body)


def _interval(bounds: tuple[str | None, str | None] | None) -> TimeInterval | None:
    return None if bounds is None else TimeInterval(start=bounds[0], end=bounds[1])


def decide(
    target: str,
    verdict: Verdict,
    when: str,
    reason: str,
    *,
    reviewer: str = "reviewer:planted",
    superseded_by: str | None = None,
) -> ReviewDecision:
    return make_decision(
        target,
        verdict,
        reviewer=reviewer,
        reason=reason,
        decided_at=when,
        superseded_by=superseded_by,
    )


def chained(
    decisions: Iterable[ReviewDecision], *, after: str | None = None
) -> list[ReviewDecision]:
    """The decisions in recorded order, each re-issued after the one before it."""
    log = DecisionLog(head=after)
    return [
        log.record(
            row.target,
            row.verdict,
            reviewer=row.reviewer,
            reason=row.reason,
            decided_at=row.decided_at,
            superseded_by=row.superseded_by,
        )
        for row in decisions
    ]
