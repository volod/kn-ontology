"""Admit references, statement endpoints, and entire reviewed identities before projection."""

from collections import defaultdict, deque
from dataclasses import dataclass

from kn_ontology.contracts.anchors import EvidenceReference, reference_id
from kn_ontology.contracts.knowledge_map import MapEvidence
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statement_set import (
    ReviewedIdentity,
    ReviewedStatement,
    StatementSet,
)
from kn_ontology.contracts.statements import ObjectValue, ProducerObject, Statement
from kn_ontology.profiles.identity import accepted_groups


@dataclass(frozen=True, slots=True)
class ScopedInputs:
    evidence: dict[str, MapEvidence]
    objects: dict[str, ProducerObject]
    identities: dict[str, ReviewedIdentity]
    groups: dict[str, str]
    claims: dict[str, ReviewedStatement]

    def concept(self, object_id: str) -> str:
        return self.groups.get(object_id, object_id)

    def members(self, concept_id: str) -> list[str]:
        identity = self.identities.get(concept_id)
        return [concept_id] if identity is None else identity.identity.members


def endpoints(statement: Statement) -> tuple[str, ...]:
    value = statement.value
    if isinstance(value, ObjectValue):
        return statement.subject, value.object_id
    return (statement.subject,)


def admit_inputs(
    snapshot: SourceSnapshot, catalog: PassageCatalog, record: StatementSet
) -> ScopedInputs:
    evidence = _catalog_evidence(snapshot, catalog)

    def admitted(refs: list[EvidenceReference]) -> bool:
        return bool(refs) and all(reference_id(row) in evidence for row in refs)

    objects = {row.object_id: row for row in record.objects if admitted(row.evidence)}
    identities = {
        row.identity.identity_id: row
        for row in record.identities
        if all(member in objects for member in row.identity.members)
    }
    groups = accepted_groups(
        {key: row.identity for key, row in identities.items()},
        {key: row.state for key, row in identities.items()},
    )
    claims = {
        row.statement.statement_id: row
        for row in record.statements
        if admitted(row.statement.evidence)
        and all(key in objects for key in endpoints(row.statement))
    }
    return ScopedInputs(evidence, objects, identities, groups, claims)


def _catalog_evidence(snapshot: SourceSnapshot, catalog: PassageCatalog) -> dict[str, MapEvidence]:
    if (snapshot.collection, snapshot.snapshot_id) != (catalog.collection, catalog.snapshot_id):
        raise ValueError("passage catalog and map must use the same snapshot")
    sources = {row.source_id: row for row in snapshot.sources}
    manifests = {
        key: {row.path: row.sha256 for row in src.artifacts} for key, src in sources.items()
    }
    evidence: dict[str, MapEvidence] = {}
    for partition in catalog.partitions:
        source = sources.get(partition.source_id)
        if source is None or source.revision_id != partition.revision_id:
            raise ValueError("passage partition differs from its snapshot revision")
        for passage in partition.passages:
            ref = passage.reference
            if manifests[source.source_id].get(ref.artifact) != ref.artifact_sha256:
                raise ValueError("passage reference differs from its snapshot manifest")
            key = reference_id(ref)
            cite = MapEvidence(
                reference_id=key,
                passage_id=passage.passage_id,
                reference=ref,
                citation=source.citation,
            )
            # One exact selector can appear under multiple producer passage keys.
            evidence.setdefault(key, cite)
    return evidence


def remove_untraceable_supersessions(claims: dict[str, ReviewedStatement]) -> None:
    """A superseded row is shared only when its full replacement chain is visible."""
    predecessors: dict[str, list[str]] = defaultdict(list)
    grounded: deque[str] = deque()
    superseded: set[str] = set()
    for key, row in claims.items():
        if row.state != "superseded":
            grounded.append(key)
        else:
            superseded.add(key)
            if row.superseded_by is not None:
                predecessors[row.superseded_by].append(key)
    while grounded:
        for key in predecessors.pop(grounded.popleft(), ()):
            superseded.remove(key)
            grounded.append(key)
    for key in superseded:
        del claims[key]
