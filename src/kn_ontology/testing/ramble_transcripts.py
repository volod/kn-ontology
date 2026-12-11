"""Two original synthetic Ramble sessions with exact, stable turn spans."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from kn_ontology.contracts.anchors import EvidenceReference, TextSelector
from kn_ontology.contracts.evidence import NoteLocator
from kn_ontology.contracts.passages import PassageCatalog, PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.snapshot.publish import LocalSnapshotPublisher

COLLECTION = "ramble:pilot"
TRANSCRIPT = "transcript.txt"
FIRST_DAY = "2026-03-01"
LATER_DAY = "2026-03-10"
ANA = "ramble:person/ana-r"
ANA_K = "ramble:person/ana-k"
BEN = "ramble:person/ben"
FIRST = "ramble:session/initial"
LATER = "ramble:session/followup"
RENAMED_TITLE = "Alpha and Beta trial follow-up"
WITHHELD_TEXT = "Internal vendor estimate for the trial."


@dataclass(frozen=True, slots=True)
class Turn:
    key: str
    speaker_id: str
    speaker: str
    text: str
    start_ms: int | None = None
    end_ms: int | None = None
    withheld: bool = False

    @property
    def line(self) -> str:
        return f"{self.speaker}: {self.text}"


@dataclass(frozen=True, slots=True)
class Session:
    source_id: str
    title: str
    day: str
    turns: tuple[Turn, ...]

    @property
    def citation(self) -> str:
        speakers = ", ".join(sorted({turn.speaker for turn in self.turns if not turn.withheld}))
        return f"{self.title} ({self.day}), {speakers}"

    def source(self) -> SourceInput:
        text = "".join(turn.line + "\n" for turn in self.turns)
        return SourceInput(
            self.source_id, (SourceArtifact(TRANSCRIPT, text.encode("utf-8")),), self.citation
        )

    def scope(self, revision_id: str, *, all_turns: bool = False) -> SourcePassages:
        start = 0
        specs = []
        for ordinal, turn in enumerate(self.turns):
            end = start + len(turn.line)
            if all_turns or not turn.withheld:
                specs.append(
                    PassageSpec(
                        document_id="transcript",
                        key=turn.key,
                        ordinal=ordinal,
                        language="en",
                        artifact=TRANSCRIPT,
                        selector=TextSelector(
                            kind="text",
                            char_start=start,
                            char_end=end,
                            locators=[NoteLocator(kind="note", file=TRANSCRIPT, anchor=turn.key)],
                        ),
                    )
                )
            start = end + 1
        return SourcePassages(
            source_id=self.source_id, revision_id=revision_id, passages=tuple(specs)
        )


SESSIONS = (
    Session(
        FIRST,
        "Trial kickoff",
        FIRST_DAY,
        (
            Turn(
                "first-choice",
                ANA,
                "Ana",
                "For Alpha, we choose the pulse probe for the trial.",
                0,
                4100,
            ),
            Turn(
                "dissent",
                BEN,
                "Ben",
                "I disagree. The thermal probe should use less power.",
                4100,
                7900,
            ),
            Turn("first-idea", ANA, "Ana", "Try a vented housing around the probe."),
            Turn("beta-plan", ANA_K, "Ana", "For Beta, I will test a pulse probe on the bench."),
        ),
    ),
    Session(
        LATER,
        "Trial follow-up",
        LATER_DAY,
        (
            Turn(
                "replacement",
                ANA,
                "Ana",
                "For Alpha, we replace the pulse probe with the thermal probe.",
                0,
                5300,
            ),
            Turn(
                "later-idea",
                BEN,
                "Ben",
                "We still want to try the vented housing for Alpha.",
                5300,
                9500,
            ),
            Turn(
                "alternative",
                ANA_K,
                "Ana",
                "I still think Alpha should keep the pulse probe until we measure savings.",
            ),
            Turn(
                "question", BEN, "Ben", "How much heat escapes the enclosure? That is still open."
            ),
            Turn("private", ANA, "Ana", WITHHELD_TEXT, withheld=True),
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class TurnEvidence:
    session: Session
    turn: Turn
    ordinal: int
    reference: EvidenceReference


@dataclass(frozen=True, slots=True)
class TranscriptFixture:
    publisher: LocalSnapshotPublisher
    snapshot: SourceSnapshot
    catalog: PassageCatalog
    turns: dict[str, TurnEvidence]
    renamed_snapshot: SourceSnapshot
    renamed_catalog: PassageCatalog


def _catalog(
    publisher: LocalSnapshotPublisher,
    snapshot: SourceSnapshot,
    sessions: Iterable[Session],
    *,
    all_turns: bool = False,
    reuse: PassageCatalog | None = None,
) -> PassageCatalog:
    revisions = {row.source_id: row.revision_id for row in snapshot.sources}
    return build_passage_catalog(
        snapshot,
        publisher,
        (row.scope(revisions[row.source_id], all_turns=all_turns) for row in sessions),
        completeness="complete",
        reuse=reuse,
    )


def build_transcripts(root: Path, *, reverse: bool = False) -> TranscriptFixture:
    sessions = SESSIONS[::-1] if reverse else SESSIONS
    store = LocalSnapshotPublisher(root)
    snapshot = store.publish(COLLECTION, [row.source() for row in sessions])
    catalog = _catalog(store, snapshot, sessions)
    wide = _catalog(store, snapshot, sessions, all_turns=True, reuse=catalog)
    refs = {row.key: row.reference for part in wide.partitions for row in part.passages}
    turns = {
        turn.key: TurnEvidence(session, turn, ordinal, refs[turn.key])
        for session in sessions
        for ordinal, turn in enumerate(session.turns)
    }
    renamed = tuple(
        replace(row, title=RENAMED_TITLE) if row.source_id == LATER else row for row in sessions
    )
    next_snapshot = store.publish(COLLECTION, [row.source() for row in renamed])
    next_catalog = _catalog(store, next_snapshot, renamed, reuse=catalog)
    if wide.diagnostics or catalog.diagnostics or next_catalog.diagnostics:
        raise ValueError("synthetic transcript spans could not be indexed")
    return TranscriptFixture(store, snapshot, catalog, turns, next_snapshot, next_catalog)
