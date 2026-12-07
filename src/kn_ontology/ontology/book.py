"""The concepts, aliases, and proposals of one book while its claims are decided.

A concept enters only from a term the book prints as a term and reads cleanly. Everything the
evidence does not settle -- an unresolved reading, two senses that one mention could mean, an
endpoint the book never defines -- becomes a proposal and never an accepted assertion.
"""

from dataclasses import dataclass, field

from kn_ontology.contracts.evidence import EvidenceRole, EvidenceSpan
from kn_ontology.contracts.ontology import (
    Concept,
    ConceptAlias,
    ConceptOrigin,
    ConceptSource,
    GlossarySource,
    IndexLocator,
    IndexSource,
    OntologyProposal,
    ProposalKind,
    ProposalReason,
    RelationKind,
)
from kn_ontology.ontology.claims import Span, TermClaim
from kn_ontology.ontology.terms import (
    concept_id,
    concept_key,
    phrase_key,
    proposal_id,
    singular_key,
)


@dataclass(slots=True)
class Draft:
    """One concept as it is built: printed label, sense, sources, and evidence."""

    concept_id: str
    key: str
    label: str
    sense: int | None
    sources: set[ConceptSource] = field(default_factory=set)
    definition: str | None = None
    evidence: list[EvidenceSpan] = field(default_factory=list)
    aliases: dict[str, tuple[str, list[str], list[EvidenceSpan]]] = field(default_factory=dict)
    locators: list[IndexLocator] = field(default_factory=list)

    def concept(self) -> Concept:
        aliases = [
            ConceptAlias(
                label=label, method="+".join(sorted(set(methods))), evidence=sorted_evidence(rows)
            )
            for _key, (label, methods, rows) in sorted(self.aliases.items())
        ]
        sources: list[ConceptOrigin] = []
        if "glossary" in self.sources:
            sources.append(GlossarySource(kind="glossary"))
        if "index" in self.sources:
            sources.append(
                IndexSource(kind="index", locators=sorted(self.locators, key=_locator_order))
            )
        return Concept(
            concept_id=self.concept_id,
            key=self.key,
            label=self.label,
            sense=self.sense,
            sources=sources,
            definition=self.definition,
            aliases=aliases,
            evidence=sorted_evidence(self.evidence),
        )


class Book:
    """Concepts by id and by key, accepted aliases, and the review proposals."""

    def __init__(self, source_sha256: str) -> None:
        self.source = source_sha256
        self.drafts: dict[str, Draft] = {}
        self.by_key: dict[str, list[str]] = {}
        self.alias_of: dict[str, str] = {}
        self.of_claim: dict[int, str] = {}
        self.proposals: dict[str, OntologyProposal] = {}

    def add(self, claim: TermClaim, sense: int | None) -> Draft:
        """The draft this term claim names, created on first sight."""
        base = concept_key(claim.label.text)
        key = base if sense is None else f"{base}#{sense}"
        cid = concept_id(self.source, key)
        draft = self.drafts.get(cid)
        if draft is None:
            draft = Draft(cid, key, " ".join(claim.label.text.split()), sense)
            self.drafts[cid] = draft
            self.by_key.setdefault(base, []).append(cid)
        self.attach(draft, claim)
        return draft

    def attach(self, draft: Draft, claim: TermClaim) -> None:
        """Add the claim's own evidence and index locators to ``draft``."""
        self.of_claim[id(claim)] = draft.concept_id
        draft.sources.add(claim.source)
        role: EvidenceRole = "term" if claim.source == "glossary" else "index-entry"
        draft.evidence.extend(claim.label.evidence(role, claim.method))
        for locator in claim.locators:
            rows = locator.span.evidence("index-entry", claim.method)
            if rows:
                draft.locators.append(
                    IndexLocator(
                        printed=locator.printed,
                        pdf_page=locator.pdf_page,
                        fitted=locator.fitted,
                        heading=locator.heading,
                        subentry=locator.subentry,
                        evidence=rows[0],
                    )
                )

    def resolve(self, text: str) -> list[str]:
        """The concepts a printed phrase names: by key, then by an accepted alias."""
        key = phrase_key(text)
        for candidate in (key, singular_key(key)):
            if candidate is None:
                continue
            if candidate in self.by_key:
                return list(self.by_key[candidate])
            if candidate in self.alias_of:
                return [self.alias_of[candidate]]
        return []

    def keys(self) -> set[str]:
        return set(self.by_key) | set(self.alias_of)

    def accept_alias(
        self, cid: str, alias: Span, method: str, evidence: list[EvidenceSpan]
    ) -> None:
        key = concept_key(alias.text)
        draft = self.drafts[cid]
        _label, methods, rows = draft.aliases.setdefault(key, (alias.readable, [], []))
        methods.append(method)
        rows.extend(row for row in evidence if row not in rows)
        self.alias_of[key] = cid

    def revoke_alias(self, key: str, owners: list[str]) -> None:
        """Withdraw an accepted alias another concept also claims, and send it to review."""
        cid = self.alias_of.pop(key, None)
        if cid is None:
            return
        entry = self.drafts[cid].aliases.pop(key, None)
        if entry is None:
            return
        label, methods, rows = entry
        for method in sorted(set(methods)):
            self.propose("alias", "ambiguous-alias", method, label, rows, candidates=owners)

    def propose(
        self,
        kind: ProposalKind,
        reason: ProposalReason,
        method: str,
        label: str,
        evidence: list[EvidenceSpan],
        *,
        relation: RelationKind | None = None,
        subject: str = "",
        obj: str = "",
        candidates: list[str] | None = None,
    ) -> None:
        if not evidence:
            return
        # The claim and the printed block that makes it, never a document offset: a re-render
        # with another section cap moves every offset and must not mint a new proposal. The
        # same claim made twice in one block is one proposal with both spans.
        pid = proposal_id(
            self.source,
            kind,
            reason,
            method,
            label,
            relation or "",
            subject,
            obj,
            evidence[0].block_key,
        )
        known = self.proposals.get(pid)
        if known is not None:
            self.proposals[pid] = known.model_copy(
                update={
                    "candidates": sorted({*known.candidates, *(candidates or [])}),
                    "evidence": sorted_evidence(_distinct([*known.evidence, *evidence])),
                }
            )
            return
        self.proposals[pid] = OntologyProposal(
            proposal_id=pid,
            kind=kind,
            reason=reason,
            method=method,
            label=label,
            relation=relation,
            subject_label=subject,
            object_label=obj,
            candidates=sorted(set(candidates or [])),
            evidence=sorted_evidence(evidence),
        )


def _distinct(rows: list[EvidenceSpan]) -> list[EvidenceSpan]:
    seen: dict[str, EvidenceSpan] = {}
    for row in rows:
        seen.setdefault(row.model_dump_json(), row)
    return list(seen.values())


def sorted_evidence(rows: list[EvidenceSpan]) -> list[EvidenceSpan]:
    unique = {row.model_dump_json(): row for row in rows}
    return sorted(unique.values(), key=_evidence_order)


def _evidence_order(row: EvidenceSpan) -> tuple[int, str, int, int, str, str]:
    return (row.page_number, row.doc_id, row.char_start, row.char_end, row.role, row.method)


def _locator_order(row: IndexLocator) -> tuple[int, str, int, str]:
    """Printing order: the index page, then the place on it."""
    return (row.evidence.page_number, row.evidence.doc_id, row.evidence.char_start, row.printed)
