"""Validate exact source spans, reviewed paths, gap closure, and audience isolation."""

from dataclasses import dataclass

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import (
    AnchorDiagnostic,
    EvidenceAnchor,
    TextEvidence,
    reference_id,
)
from kn_ontology.contracts.coverage import CoverageReport
from kn_ontology.contracts.knowledge_map import KnowledgeMap, MapEdge, node_id
from kn_ontology.contracts.passages import Passage, PassageCatalog
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.coverage.review import compare_coverage
from kn_ontology.devtools.nadra.cases import GAP, TRIAGE
from kn_ontology.devtools.nadra.curation import BASIN, COLLAR, IDENTITY, OUTLET
from kn_ontology.devtools.nadra.fixture import (
    ORCHARD,
    TERRACE,
    TRIAL,
    UPDATED,
)
from kn_ontology.devtools.nadra.protocol import span_key
from kn_ontology.maps.neighborhood import neighborhood
from kn_ontology.maps.project import MapProjection
from kn_ontology.snapshot.publish import LocalSnapshotPublisher


@dataclass(frozen=True, slots=True)
class View:
    snapshot: SourceSnapshot
    catalog: PassageCatalog
    projection: MapProjection
    coverage: CoverageReport

    def maps(self) -> tuple[KnowledgeMap, ...]:
        return (
            self.projection.topic,
            self.projection.source,
            self.projection.cross_source,
            self.projection.review,
        )

    def resolver(self, store: LocalSnapshotPublisher) -> EvidenceResolver:
        keys = {
            reference_id(row.reference) for part in self.catalog.partitions for row in part.passages
        }
        return EvidenceResolver(
            [self.snapshot], store, {"text": TextResolver()}, lambda ref: reference_id(ref) in keys
        )


def exact_citations(view: View, store: LocalSnapshotPublisher) -> bool:
    resolver = view.resolver(store)
    expected = {(doc.source_id, key): text for doc in UPDATED for _, key, text in doc.passages}
    titles = {doc.source_id: doc.citation for doc in UPDATED}
    passages = {
        reference_id(row.reference): row
        for part in view.catalog.partitions
        for row in part.passages
    }
    if not all(
        _opens_original(resolver, row, expected[span_key(row)]) for row in passages.values()
    ):
        return False
    cites = [cite for graph in view.maps() for cite in graph.evidence]
    cites.extend(cite for row in view.coverage.findings for cite in row.evidence)
    return all(
        cite.reference_id in passages
        and cite.reference == passages[cite.reference_id].reference
        and cite.passage_id == passages[cite.reference_id].passage_id
        and cite.citation == titles[cite.reference.source_id]
        for cite in cites
    )


def _opens_original(resolver: EvidenceResolver, passage: Passage, expected: str) -> bool:
    anchor = resolver.resolve(passage.reference)
    return (
        isinstance(anchor, EvidenceAnchor)
        and isinstance(anchor.evidence, TextEvidence)
        and anchor.evidence.text == passage.text == expected
        and anchor.reference == passage.reference
    )


def cross_source_path(view: View) -> dict[str, object] | None:
    """Find a two-book alignment and follow its canonical concept to the drainage claim."""
    cross, topic = view.projection.cross_source, view.projection.topic
    left, right = node_id("member", BASIN), node_id("member", COLLAR)
    hub, outlet = node_id("concept", IDENTITY.identity_id), node_id("concept", OUTLET)
    if all(row.node_id != left for row in cross.nodes):
        return None
    reached = neighborhood(cross, left, max_hops=2)
    member_edges = {(row.subject, row.object): row for row in reached.edges}
    if (hub, left) not in member_edges or (hub, right) not in member_edges:
        return None
    links = [member_edges[hub, left], member_edges[hub, right]]
    ordered_sources = [
        {cite.reference.source_id for cite in cross.evidence if cite.reference_id in row.evidence}
        for row in links
    ]
    if ordered_sources != [{ORCHARD}, {TERRACE}]:
        return None
    drainage = _drainage_edge(topic, hub, outlet)
    if drainage is None:
        return None
    return {
        "cross_source_nodes": [left, hub, right],
        "cross_source_edges": [row.edge_id for row in links],
        "topic_nodes": [hub, outlet],
        "topic_edge": drainage.edge_id,
        "reference_ids": [key for row in (*links, drainage) for key in row.evidence],
    }


def _drainage_edge(topic: KnowledgeMap, hub: str, outlet: str) -> MapEdge | None:
    terrace_refs = {
        row.reference_id for row in topic.evidence if row.reference.source_id == TERRACE
    }
    return next(
        (
            row
            for row in topic.edges
            if (row.subject, row.object, row.relation) == (hub, outlet, "drains-to")
            and row.claim
            and row.claim.reviewed.state == "accepted"
            and terrace_refs.intersection(row.evidence)
        ),
        None,
    )


def planted_update(before: View, after: View) -> bool:
    initial = {row.expectation.expectation_id: row for row in before.coverage.findings}
    updated = {row.expectation.expectation_id: row for row in after.coverage.findings}
    changes = compare_coverage(before.coverage, after.coverage)
    return (
        {key: row.status for key, row in initial.items()}
        == {row.question.key: row.status for row in TRIAGE}
        and [(row.expectation_id, row.before, row.after) for row in changes]
        == [(GAP, "missing", "covered")]
        and [row.reference.source_id for row in updated[GAP].evidence] == [TRIAL]
        and all(initial[key] == updated[key] for key in initial.keys() - {GAP})
    )


def withheld(broad: View, narrow: View, clean: View, store: LocalSnapshotPublisher) -> bool:
    # Keep the same broader manifest in both narrow controls, changing only the supplied record.
    broad_hits = broad.projection.index.search("downhill")
    narrow_hits = narrow.projection.index.search("downhill")
    withheld_passages = next(
        part.passages for part in broad.catalog.partitions if part.source_id == TERRACE
    )
    denied = narrow.resolver(store).resolve(withheld_passages[0].reference)
    return (
        narrow.maps() == clean.maps()
        and narrow.coverage == clean.coverage
        and broad_hits.total == 1
        and narrow_hits.total == 0
        and narrow_hits.passage_count == broad_hits.passage_count - len(withheld_passages)
        and narrow_hits.source_count == broad_hits.source_count - 1
        and any(row.facet == "property:drains-to" for row in broad.projection.topic.facets)
        and all(row.facet != "property:drains-to" for row in narrow.projection.topic.facets)
        and all(
            cite.reference.source_id != TERRACE for view in narrow.maps() for cite in view.evidence
        )
        and isinstance(denied, AnchorDiagnostic)
        and denied.code == "access-denied"
    )


def retains_uncertainty(initial: View, unreadable: View) -> bool:
    findings = {row.expectation.expectation_id: row for row in unreadable.coverage.findings}
    return (
        any(
            edge.relation == "runoff-effect"
            and edge.claim
            and edge.claim.reviewed.state == "proposed"
            for edge in initial.projection.review.edges
        )
        and all(edge.relation != "runoff-effect" for edge in initial.projection.topic.edges)
        and [row.code for row in unreadable.catalog.diagnostics] == ["undecodable"]
        and unreadable.coverage.basis.completeness == "partial"
        and findings[GAP].status == "unknown-input"
        and findings["runoff"].status == "weak"
    )
