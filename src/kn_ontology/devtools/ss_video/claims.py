"""Select the supported post-verifier event and unresolved proposal forms."""

from dataclasses import dataclass
from typing import Literal

from kn_ontology.devtools.ss_video.archive import PROPOSALS, TIMELINE, Archive, Event, Node, Seconds


@dataclass(frozen=True, slots=True)
class Candidate:
    artifact: Literal["timeline.json", "proposals.jsonl"]
    producer_id: str
    track_id: str
    start: Seconds
    end: Seconds
    region: Node | None = None

    @property
    def verified(self) -> bool:
        return self.artifact == TIMELINE


@dataclass(frozen=True, slots=True)
class RefusedRow:
    artifact: str
    producer_id: str
    code: str


def _active[T](rows: dict[str, T], supersessions: dict[str, str], count: int) -> list[T]:
    if len(rows) != count:
        raise ValueError("duplicate producer row ID")
    for parent in supersessions.values():
        if parent not in rows:
            raise ValueError(f"producer supersession names an absent row: {parent}")
    # A superseded row, including every member of a malformed cycle, is never projected.
    superseded = set(supersessions.values())
    return [row for key, row in rows.items() if key not in superseded]


def _track(archive: Archive, entity: str) -> str | None:
    node = archive.nodes.get(entity)
    track = node.track_id if node and node.kind == "track" else entity
    return track if track in archive.tracks else None


def _participants(archive: Archive, event: Event) -> tuple[str, Node] | None:
    if len(event.participants) != 2:
        return None
    subject, target = event.participants
    track, region = _track(archive, subject), archive.nodes.get(target)
    if track is None or region is None or region.kind != "region":
        return None
    return track, region


def _has_track_evidence(archive: Archive, event: Event, track: str) -> bool:
    paths = {row.path for row in archive.source.artifacts}
    return any(
        track in row.track_ids and (row.mask_ref in paths or row.geometry_ref in paths)
        for row in event.evidence
    )


def candidates(archive: Archive) -> tuple[list[Candidate], list[RefusedRow]]:
    events = _active(
        {row.event_id: row for row in archive.timeline.events},
        {row.event_id: row.supersedes for row in archive.timeline.events if row.supersedes},
        len(archive.timeline.events),
    )
    proposals = _active(
        {row.proposal_id: row for row in archive.proposals},
        {row.proposal_id: row.supersedes for row in archive.proposals if row.supersedes},
        len(archive.proposals),
    )
    accepted, refusals = _events(archive, events)
    for row in proposals:
        if (row.verification_status, row.claim_kind, row.predicate) != (
            "uncertain",
            "action",
            "picked_up",
        ):
            continue
        track = _track(archive, row.subject_id or "")
        if track is None or row.start_sec is None or row.end_sec is None:
            refusals.append(RefusedRow(PROPOSALS, row.proposal_id, "unbound-proposal"))
            continue
        accepted.append(Candidate(PROPOSALS, row.proposal_id, track, row.start_sec, row.end_sec))
    return accepted, refusals


def _events(archive: Archive, events: list[Event]) -> tuple[list[Candidate], list[RefusedRow]]:
    candidates, refusals = [], []
    for row in events:
        if (row.verification.status, row.type) != ("accepted", "entered_region"):
            continue
        participants = _participants(archive, row)
        if participants is None:
            refusals.append(RefusedRow(TIMELINE, row.event_id, "unbound-participants"))
            continue
        track, region = participants
        if not _has_track_evidence(archive, row, track):
            refusals.append(RefusedRow(TIMELINE, row.event_id, "missing-verifier-evidence"))
            continue
        candidates.append(
            Candidate(TIMELINE, row.event_id, track, row.start_sec, row.end_sec, region)
        )
    return candidates, refusals
