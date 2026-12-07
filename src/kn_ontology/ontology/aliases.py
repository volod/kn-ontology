"""Accept an alias only when it names one concept and no other concept claims the name.

A parenthetical headword alias, ``Also called X``, ``X: See Y``, an index ``X, see Y``, and a body
``X, also called Y,`` are all alias claims. An alias two concepts claim, or one that is another
concept's own term, is ambiguous and goes to review for every claim that printed it.
"""

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import ProposalReason
from kn_ontology.ontology.book import Book
from kn_ontology.ontology.claims import AliasClaim
from kn_ontology.ontology.terms import concept_key, phrase_key

_GLOSSARY_ALIASES = frozenset({"glossary-parenthetical", "glossary-also-called", "glossary-see"})


def glossary_alias_owners(book: Book, aliases: list[AliasClaim]) -> dict[str, str]:
    """Alias key to its one glossary owner, for index headings printed under the alias."""
    owners: dict[str, set[str]] = {}
    for claim in aliases:
        if claim.method not in _GLOSSARY_ALIASES or claim.alias.tainted or claim.owner.tainted:
            continue
        found = _owner(book, claim)
        if len(found) == 1:
            owners.setdefault(concept_key(claim.alias.text), set()).update(found)
    return {
        key: next(iter(found))
        for key, found in owners.items()
        if len(found) == 1 and key not in book.by_key
    }


def _owner(book: Book, claim: AliasClaim) -> list[str]:
    if claim.claim is not None and id(claim.claim) in book.of_claim:
        return [book.of_claim[id(claim.claim)]]
    return list(book.by_key.get(phrase_key(claim.owner.text), []))


def accept_aliases(book: Book, aliases: list[AliasClaim]) -> None:
    """Accept each alias whose one owner no other concept contests; propose the rest."""
    decided: dict[str, list[tuple[AliasClaim, str]]] = {}
    for claim in aliases:
        owner = _alias_owner(book, claim)
        if owner is not None:
            decided.setdefault(concept_key(claim.alias.text), []).append((claim, owner))
    for key, claimed in sorted(decided.items()):
        owners = sorted({cid for _claim, cid in claimed} | set(book.by_key.get(key, [])))
        previous = book.alias_of.get(key)
        if previous is not None and previous not in owners:
            owners = sorted({*owners, previous})
            book.revoke_alias(key, owners)
        for claim, cid in claimed:
            if owners != [cid]:
                _propose_alias(book, claim, "ambiguous-alias", owners)
            elif book.drafts[cid].key.split("#")[0] != key:
                book.accept_alias(cid, claim.alias, claim.method, _alias_evidence(claim))


def _alias_owner(book: Book, claim: AliasClaim) -> str | None:
    """The one concept the alias names, or none after proposing why not."""
    if claim.alias.tainted or claim.owner.tainted:
        _propose_alias(book, claim, "unresolved-text", [])
        return None
    found = _owner(book, claim)
    if not found:
        _propose_alias(book, claim, "ungrounded-endpoint", [])
        return None
    if len(found) > 1:
        _propose_alias(book, claim, "ambiguous-term", found)
        return None
    return found[0]


def _propose_alias(
    book: Book, claim: AliasClaim, reason: ProposalReason, candidates: list[str]
) -> None:
    book.propose(
        "alias",
        reason,
        claim.method,
        claim.alias.readable,
        _alias_evidence(claim),
        obj=claim.owner.readable,
        candidates=candidates,
    )


def _alias_evidence(claim: AliasClaim) -> list[EvidenceSpan]:
    return claim.alias.evidence("alias", claim.method) + claim.owner.evidence("term", claim.method)
