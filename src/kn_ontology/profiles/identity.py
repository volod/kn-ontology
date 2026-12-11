"""Cross-source identity: accepted mappings and reviewed proposals group objects; labels never do.

Objects of one type whose accepted ``exactMatch`` mappings name the same pinned reference concept
form a mapping identity, accepted because its mappings were. Any other shared reference, such as a
``closeMatch``, a mapping still proposed, or objects of different types, is an ``unsafe-identity``
lead. A producer's review proposal names its members and stays proposed until a decision accepts
it. Accepted identities are disjoint. Objects with one label outside a common accepted identity
are a ``shared-label`` lead: a homonym stays apart until a reviewer decides otherwise.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping

from pydantic import ValidationError

from kn_ontology.contracts.profile_diagnostics import (
    ProfileCode,
    ProfileDiagnostic,
    profile_diagnostic,
)
from kn_ontology.contracts.profiles import ConceptRef
from kn_ontology.contracts.statement_set import IdentityProposal, StatementState, make_identity
from kn_ontology.contracts.statements import ProducerObject
from kn_ontology.profiles.validate import payload_target

ACCEPTED: StatementState = "accepted"
IdentityInput = IdentityProposal | Mapping[str, object]


def mapping_identities(
    objects: Mapping[str, ProducerObject],
) -> tuple[dict[str, IdentityProposal], list[ProfileDiagnostic]]:
    """Identities from accepted exact mappings, and leads for every unsafe shared reference."""
    sharing: dict[tuple[str, str], list[tuple[ProducerObject, bool]]] = defaultdict(list)
    for row in objects.values():
        for mapping in row.mappings:
            exact = mapping.kind == "exactMatch" and mapping.state == ACCEPTED
            sharing[(mapping.scheme_id, mapping.reference_id)].append((row, exact))
    found: dict[str, IdentityProposal] = {}
    diagnostics: list[ProfileDiagnostic] = []
    for (scheme_id, reference_id), rows in sorted(sharing.items()):
        reference = ConceptRef(scheme_id=scheme_id, reference_id=reference_id)
        proposal, lead = _shared_reference(reference, rows)
        if proposal is not None:
            found[proposal.identity_id] = proposal
        if lead is not None:
            diagnostics.append(lead)
    return found, diagnostics


def _shared_reference(
    reference: ConceptRef, rows: list[tuple[ProducerObject, bool]]
) -> tuple[IdentityProposal | None, ProfileDiagnostic | None]:
    """The identity that objects sharing one reference form, and a lead for any unsafe rest."""
    everyone = sorted({row.object_id for row, _ in rows})
    exact = {row.object_id: row for row, accepted in rows if accepted}
    members = sorted(exact)
    proposal = None
    if len(members) > 1 and len({row.type for row in exact.values()}) == 1:
        proposal = make_identity(exact[members[0]].label, members, reference=reference)
    if len(everyone) < 2 or (proposal is not None and members == everyone):
        return proposal, None
    detail = (
        f"{', '.join(everyone)} share {reference.reference_id}; only an accepted exactMatch "
        "between objects of one type groups them"
    )
    return proposal, profile_diagnostic(everyone[0], "unsafe-identity", detail)


def reviewed_identities(
    inputs: Iterable[IdentityInput], objects: Mapping[str, ProducerObject]
) -> tuple[dict[str, IdentityProposal], list[ProfileDiagnostic]]:
    """The admitted review proposals: known members of one type, on the review basis."""
    found: dict[str, IdentityProposal] = {}
    diagnostics: list[ProfileDiagnostic] = []
    for payload in inputs:
        try:
            row = (
                payload
                if isinstance(payload, IdentityProposal)
                else IdentityProposal.model_validate(payload)
            )
        except ValidationError as exc:
            detail = str(exc.errors()[0]["msg"])
            diagnostics.append(profile_diagnostic(payload_target(payload), "malformed", detail))
            continue
        problem = _proposal_problem(row, objects)
        if problem is None:
            found[row.identity_id] = row
        else:
            diagnostics.append(profile_diagnostic(row.identity_id, *problem))
    return found, diagnostics


def accept_disjoint(
    proposals: Mapping[str, IdentityProposal],
) -> tuple[dict[str, StatementState], list[ProfileDiagnostic]]:
    """Accept mapping identities in ID order unless one shares a member with an earlier one."""
    states: dict[str, StatementState] = {}
    taken: set[str] = set()
    diagnostics: list[ProfileDiagnostic] = []
    for key in sorted(proposals):
        members = set(proposals[key].members)
        if members & taken:
            detail = f"{', '.join(sorted(members & taken))} already belong to an accepted identity"
            diagnostics.append(profile_diagnostic(key, "overlapping-identity", detail))
            continue
        taken |= members
        states[key] = ACCEPTED
    return states, diagnostics


def accepted_groups(
    proposals: Mapping[str, IdentityProposal], states: Mapping[str, str]
) -> dict[str, str]:
    """Each grouped object's accepted identity ID."""
    return {
        member: key
        for key, row in proposals.items()
        if states.get(key) == ACCEPTED
        for member in row.members
    }


def shared_label_leads(
    objects: Mapping[str, ProducerObject], groups: Mapping[str, str]
) -> list[ProfileDiagnostic]:
    """A lead for each label that objects outside one common accepted identity share."""
    by_label: dict[str, list[str]] = defaultdict(list)
    for row in objects.values():
        by_label[row.label.casefold()].append(row.object_id)
    leads: list[ProfileDiagnostic] = []
    for label, keys in sorted(by_label.items()):
        members = sorted(keys)
        if len(members) < 2 or len({groups.get(key, key) for key in members}) == 1:
            continue
        detail = f"label {label!r} is shared by {', '.join(members)}; a label alone groups nothing"
        leads.append(profile_diagnostic(members[0], "shared-label", detail))
    return leads


def _proposal_problem(
    row: IdentityProposal, objects: Mapping[str, ProducerObject]
) -> tuple[ProfileCode, str] | None:
    if row.basis != "review":
        return "malformed", "mapping identities derive from accepted mappings, not proposals"
    missing = [key for key in row.members if key not in objects]
    if missing:
        return "unknown-object", f"members {', '.join(missing)} are not admitted"
    if len({objects[key].type for key in row.members}) > 1:
        return "identity-type", "an identity groups objects of one type"
    return None
