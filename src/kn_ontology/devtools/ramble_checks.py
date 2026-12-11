"""Verify the planted questions and original source turns across Ramble map exports."""

from dataclasses import dataclass

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import EvidenceAnchor, TextEvidence, reference_id
from kn_ontology.contracts.knowledge_map import KnowledgeMap, MapEdge, MapEvidence, node_id
from kn_ontology.maps.project import MapProjection
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.testing.ramble_review import IDEA, QUESTION, THERMAL, RambleReview
from kn_ontology.testing.ramble_transcripts import (
    ANA,
    ANA_K,
    FIRST,
    LATER,
    RENAMED_TITLE,
    WITHHELD_TEXT,
    TurnEvidence,
)

type Views = dict[str, MapProjection]


def maps(projection: MapProjection) -> tuple[KnowledgeMap, ...]:
    return projection.topic, projection.source, projection.cross_source, projection.review


def _edge(view: KnowledgeMap, statement_id: str) -> MapEdge | None:
    return next(
        (
            edge
            for edge in view.edges
            if edge.claim and edge.claim.reviewed.statement.statement_id == statement_id
        ),
        None,
    )


def _ids(view: KnowledgeMap) -> set[str]:
    return {edge.claim.reviewed.statement.statement_id for edge in view.edges if edge.claim}


@dataclass(frozen=True, slots=True)
class PilotChecks:
    review: RambleReview
    views: Views

    def _answer(
        self, view: KnowledgeMap, edge: MapEdge, evidence: dict[str, TurnEvidence]
    ) -> dict[str, object]:
        nodes = {node.node_id: node for node in view.nodes}
        references = {row.reference_id: row for row in view.evidence}
        if edge.claim is None:
            raise ValueError("an answer needs a statement edge")
        reviewed = edge.claim.reviewed
        keys = sorted(
            edge.evidence, key=lambda key: (evidence[key].session.day, evidence[key].ordinal)
        )
        return {
            "view": view.kind,
            "statement_id": reviewed.statement.statement_id,
            "review_state": reviewed.state,
            "superseded_by": reviewed.superseded_by,
            "edge_id": edge.edge_id,
            "subject": nodes[edge.subject].label,
            "value": nodes[edge.object].label,
            "evidence": [turn_row(evidence[key], references[key].citation) for key in keys],
        }

    def answers(self) -> dict[str, dict[str, dict[str, object]]]:
        evidence = {
            reference_id(row.reference): row for row in self.review.transcript.turns.values()
        }
        statements = self.review.candidates()
        targets = ("first-choice", "replacement", "dissent", "idea", "question")
        result = {}
        for name in ("topic", "project-alpha", "time-first", "status-open"):
            projection = self.views[name]
            rows = {}
            for target in targets:
                for view in (projection.topic, projection.review):
                    if edge := _edge(view, statements[target].statement_id):
                        rows[target] = self._answer(view, edge, evidence)
                        break
            result[name] = rows
        return result

    def turn_index(self) -> dict[str, dict[str, object]]:
        return {
            reference_id(row.reference): turn_row(row, row.session.citation)
            for row in self.review.transcript.turns.values()
            if not row.turn.withheld
        }

    def traces_change(self, projection: MapProjection) -> bool:
        candidates = self.review.candidates()
        first, replacement = (candidates[key] for key in ("first-choice", "replacement"))
        old = _edge(projection.review, first.statement_id)
        new = _edge(projection.topic, replacement.statement_id)
        if old is None or old.claim is None or new is None or new.claim is None:
            return False
        rendered = map_markdown(projection.review)
        return (
            old.claim.reviewed.state == "superseded"
            and old.claim.reviewed.superseded_by == replacement.statement_id
            and new.claim.reviewed.state == "accepted"
            and new.object == node_id("concept", THERMAL)
            and old.evidence
            == (reference_id(self.review.transcript.turns["first-choice"].reference),)
            and new.evidence
            == (reference_id(self.review.transcript.turns["replacement"].reference),)
            and f"[Replacement statement](#{new.edge_id})".encode("ascii") in rendered
        )

    def citations_resolve(self) -> bool:
        fixture = self.review.transcript
        expected = {
            reference_id(row.reference): row
            for row in fixture.turns.values()
            if not row.turn.withheld
        }
        for projection in self.views.values():
            snapshot = fixture.publisher.snapshot(projection.topic.snapshot_id)
            resolver = EvidenceResolver(
                [snapshot],
                fixture.publisher,
                {"text": TextResolver()},
                lambda ref: reference_id(ref) in expected,
            )
            titles = {source.source_id: source.citation for source in snapshot.sources}
            for view in maps(projection):
                if not all(_cites_turn(row, resolver, expected, titles) for row in view.evidence):
                    return False
        return True

    def keeps_uncertainty(self, projection: MapProjection) -> bool:
        claimed = self.review.candidates()
        alternative = claimed["alternative"].statement_id
        replacement = claimed["replacement"].statement_id
        review = _edge(projection.review, alternative)
        if review is None or review.claim is None:
            return False
        return (
            review.claim.reviewed.state == "proposed"
            and any(
                set(pair.statements) == {alternative, replacement}
                for pair in projection.review.conflicts
            )
            and _edge(projection.topic, alternative) is None
            and _edge(projection.topic, claimed["dissent"].statement_id) is not None
            and _edge(projection.topic, claimed["question"].statement_id) is not None
        )

    def scoped_views(self) -> bool:
        candidates = self.review.candidates()
        early = self.views["time-first"]
        beta = self.views["project-beta"]
        status = self.views["status-open"]
        ids = {key: row.statement_id for key, row in candidates.items()}
        old = _edge(early.topic, ids["first-choice"])
        return (
            old is not None
            and old.claim is not None
            and old.claim.reviewed.state == "accepted"
            and {row.reference.source_id for row in early.source.evidence} == {FIRST}
            and _ids(beta.topic) == {ids["beta"]}
            and _ids(status.topic) == {ids[key] for key in ("idea", "hypothesis", "question")}
            and any(row.record_id == QUESTION for row in status.topic.nodes)
        )

    def stable_after_rename(self) -> bool:
        base, renamed = (self.views[key].topic for key in ("topic", "renamed"))
        left = {row.reference_id: row for row in base.evidence}
        right = {row.reference_id: row for row in renamed.evidence}
        idea = next(row for row in base.nodes if row.record_id == IDEA)
        return (
            base.snapshot_id != renamed.snapshot_id
            and base.nodes == renamed.nodes
            and base.edges == renamed.edges
            and left.keys() == right.keys()
            and {left[key].reference.source_id for key in idea.evidence} == {FIRST, LATER}
            and all(
                row.reference == right[key].reference
                and (right[key].citation or "").startswith(RENAMED_TITLE)
                if row.reference.source_id == LATER
                else row == right[key]
                for key, row in left.items()
            )
        )

    def keeps_homonyms(self) -> bool:
        base = self.views["topic"]
        homonyms = {node.record_id for node in base.topic.nodes if node.label == "Ana"}
        rejections = [
            node.alignment
            for node in base.review.nodes
            if node.alignment and node.alignment.reviewed.state == "rejected"
        ]
        return homonyms == {ANA, ANA_K} and any(
            set(row.reviewed.identity.members) == homonyms for row in rejections
        )

    def private_material_absent(self) -> bool:
        return all(
            marker not in map_json(view)
            for projection in self.views.values()
            for view in maps(projection)
            for marker in (WITHHELD_TEXT.encode("ascii"), b"model:planted", b'"anchor": "private"')
        )


def turn_row(row: TurnEvidence, citation: str | None) -> dict[str, object]:
    return {
        "turn": row.turn.key,
        "speaker_id": row.turn.speaker_id,
        "speaker": row.turn.speaker,
        "session_id": row.session.source_id,
        "date": row.session.day,
        "ordinal": row.ordinal,
        "start_ms": row.turn.start_ms,
        "end_ms": row.turn.end_ms,
        "text": row.turn.line,
        "reference_id": reference_id(row.reference),
        "reference": row.reference.model_dump(mode="json"),
        "citation": citation,
    }


def _cites_turn(
    cited: MapEvidence,
    resolver: EvidenceResolver,
    expected: dict[str, TurnEvidence],
    titles: dict[str, str | None],
) -> bool:
    turn = expected.get(cited.reference_id)
    opened = resolver.resolve(cited.reference)
    return (
        turn is not None
        and cited.reference == turn.reference
        and cited.citation == titles[turn.session.source_id]
        and isinstance(opened, EvidenceAnchor)
        and isinstance(opened.evidence, TextEvidence)
        and opened.evidence.text == turn.turn.line
    )
