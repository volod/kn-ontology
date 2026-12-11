"""Project complementary maps and a lexical index from one admitted passage catalog."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from functools import cached_property

from kn_ontology.contracts.knowledge_map import FacetCount, KnowledgeMap, MapKind
from kn_ontology.contracts.passages import PassageCatalog
from kn_ontology.contracts.profiles import DomainProfile, ProfileRef, profile_ref
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.contracts.statement_set import ConflictFinding, StatementSet
from kn_ontology.maps.facets import facet_selections, matching_claims
from kn_ontology.maps.graph import Graph, add_alignments, add_claims, add_concepts, concept_ids
from kn_ontology.maps.scope import ScopedInputs, admit_inputs, remove_untraceable_supersessions
from kn_ontology.maps.source import add_sources
from kn_ontology.passages.build import restrict_passage_catalog
from kn_ontology.passages.search import PassageIndex
from kn_ontology.profiles.conflicts import find_conflicts


@dataclass(frozen=True)
class MapProjection:
    """The views on one audience scope and its faceted lexical search."""

    topic: KnowledgeMap
    source: KnowledgeMap
    cross_source: KnowledgeMap
    review: KnowledgeMap
    _catalog: PassageCatalog

    @cached_property
    def index(self) -> PassageIndex:
        return PassageIndex(self._catalog)


def project_knowledge_maps(
    snapshot: SourceSnapshot,
    catalog: PassageCatalog,
    profile: DomainProfile,
    record: StatementSet,
    *,
    facets: Mapping[str, Collection[str]] | None = None,
) -> MapProjection:
    """Use admitted references and profile-declared facets for every graph and query."""
    if profile_ref(profile) != record.profile:
        raise ValueError("statement set and map must use the same profile")
    scope = admit_inputs(snapshot, catalog, record)
    keys, filters = facet_selections(profile, facets)
    claims, counts = matching_claims(list(scope.claims.values()), keys, filters, scope.groups)
    accepted = [row for row in claims if row.state == "accepted"]
    concepts = concept_ids(scope, accepted, filtered=bool(filters))
    decisions = {row.decision_id: row for row in record.decisions}
    topic, source, cross = Graph(), Graph(), Graph()
    for graph in (topic, source, cross):
        add_concepts(graph, scope, concepts)
    add_claims(topic, scope, accepted, decisions)
    add_alignments(cross, scope, concepts, decisions, review=False)
    scoped_catalog = catalog
    if filters:
        scoped_catalog = restrict_passage_catalog(catalog, topic.references())
    add_sources(
        source,
        scope,
        (passage for partition in scoped_catalog.partitions for passage in partition.passages),
        concepts,
        accepted,
    )

    reviewed = {row.statement.statement_id: row for row in claims}
    remove_untraceable_supersessions(reviewed)
    review, review_claims = Graph(), list(reviewed.values())
    review_concepts = concept_ids(scope, review_claims, filtered=bool(filters))
    add_concepts(review, scope, review_concepts)
    add_claims(review, scope, review_claims, decisions)
    add_alignments(review, scope, review_concepts, decisions, review=True)
    conflicts = find_conflicts(
        profile,
        (row.statement for row in review_claims),
        {key: row.state for key, row in reviewed.items()},
        scope.groups,
    )
    context = _ViewContext(scoped_catalog, record.profile, scope, counts)
    return MapProjection(
        context.view("topic", topic),
        context.view("source", source),
        context.view("cross-source", cross),
        context.view("review", review, tuple(conflicts)),
        scoped_catalog,
    )


@dataclass(frozen=True, slots=True)
class _ViewContext:
    catalog: PassageCatalog
    profile: ProfileRef
    scope: ScopedInputs
    counts: tuple[FacetCount, ...]

    def view(
        self,
        kind: MapKind,
        graph: Graph,
        conflicts: tuple[ConflictFinding, ...] = (),
    ) -> KnowledgeMap:
        return KnowledgeMap(
            kind=kind,
            collection=self.catalog.collection,
            snapshot_id=self.catalog.snapshot_id,
            profile=self.profile,
            completeness="partial"
            if self.catalog.diagnostics
            else self.catalog.declared_completeness,
            nodes=tuple(graph.nodes[key] for key in sorted(graph.nodes)),
            edges=tuple(graph.edges[key] for key in sorted(graph.edges)),
            evidence=tuple(self.scope.evidence[key] for key in sorted(graph.references())),
            facets=self.counts,
            conflicts=conflicts,
        )
