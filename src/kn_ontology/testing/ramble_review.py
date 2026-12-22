"""Producer-authored candidates and curator decisions for the Ramble pilot."""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from kn_ontology.contracts.profiles import DomainProfile, ObjectRange, ObjectType
from kn_ontology.contracts.statement_set import make_identity
from kn_ontology.contracts.statements import ProducerObject, Statement
from kn_ontology.profiles.build import StatementReport, build_statement_set
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.profiles import planted_scheme, transcript_profile
from kn_ontology.testing.ramble_transcripts import (
    ANA,
    ANA_K,
    BEN,
    FIRST_DAY,
    LATER_DAY,
    TranscriptFixture,
)
from kn_ontology.testing.statements import (
    Claim,
    ValueInput,
    bind,
    chained,
    decide,
    lit,
    obj,
    producer_object,
)

CHOICE = "ramble:decision/trial-probe"
PULSE = "ramble:component/pulse"
THERMAL = "ramble:component/thermal"
IDEA = "ramble:idea/vented-housing"
HYPOTHESIS = "ramble:hypothesis/thermal-power"
QUESTION = "ramble:question/escaping-heat"
BETA_PLAN = "ramble:decision/bench-probe"
OBJECTS = (
    (ANA, "person", "Ana", ("first-choice", "replacement")),
    (ANA_K, "person", "Ana", ("beta-plan", "alternative")),
    (BEN, "person", "Ben", ("dissent", "later-idea", "question")),
    (CHOICE, "decision", "Trial probe choice", ("first-choice", "replacement")),
    (BETA_PLAN, "decision", "Bench probe choice", ("beta-plan",)),
    (PULSE, "component", "Pulse probe", ("first-choice", "beta-plan")),
    (THERMAL, "component", "Thermal probe", ("dissent", "replacement")),
    (IDEA, "idea", "Vented housing", ("first-idea", "later-idea")),
    (HYPOTHESIS, "hypothesis", "Thermal power savings", ("dissent",)),
    (QUESTION, "question", "Escaping heat", ("question",)),
)


def ramble_profile(root: Path) -> tuple[DomainProfile, Scheme]:
    root.mkdir(parents=True, exist_ok=True)
    scheme = planted_scheme(root)
    base = transcript_profile(scheme.metadata)
    types = [
        *base.object_types,
        ObjectType(name="hypothesis", label="Hypothesis"),
        ObjectType(name="question", label="Open question"),
    ]
    properties = {row.name: row for row in base.properties}
    properties["proposes"] = properties["proposes"].model_copy(
        update={
            "qualifiers": ["project", "session", "stance"],
            "range": ObjectRange(kind="object", types=["component", "idea", "hypothesis"]),
        }
    )
    properties["status"] = properties["status"].model_copy(
        update={"subject_types": ["idea", "hypothesis", "question"]}
    )
    profile = DomainProfile(
        namespace="ramble-pilot",
        version="1.0.0",
        label="Ramble Session pilot",
        schemes=base.schemes,
        object_types=types,
        properties=list(properties.values()),
        qualifiers=base.qualifiers,
        facets=base.facets,
    )
    return profile, scheme


@dataclass(frozen=True, slots=True)
class Candidate:
    name: str
    subject: str
    property: str
    value: ValueInput
    turns: tuple[str, ...]
    project: str = "alpha"
    stance: str | None = None
    effective: tuple[str | None, str | None] | None = None


CANDIDATES = (
    Candidate(
        "first-choice",
        CHOICE,
        "chooses",
        obj(PULSE),
        ("first-choice",),
        effective=(FIRST_DAY, None),
    ),
    Candidate(
        "replacement",
        CHOICE,
        "chooses",
        obj(THERMAL),
        ("replacement",),
        effective=(LATER_DAY, None),
    ),
    Candidate(
        "alternative", CHOICE, "chooses", obj(PULSE), ("alternative",), effective=(LATER_DAY, None)
    ),
    Candidate("dissent", BEN, "proposes", obj(HYPOTHESIS), ("dissent",), stance="dissent"),
    Candidate("idea", IDEA, "status", lit("open"), ("first-idea", "later-idea")),
    Candidate("idea-initial", ANA, "proposes", obj(IDEA), ("first-idea",), stance="support"),
    Candidate("hypothesis", HYPOTHESIS, "status", lit("open"), ("dissent",)),
    Candidate("question", QUESTION, "status", lit("open"), ("question",)),
    Candidate("beta", BETA_PLAN, "chooses", obj(PULSE), ("beta-plan",), project="beta"),
    Candidate("private", IDEA, "status", lit("dropped"), ("private",)),
)


@dataclass(frozen=True, slots=True)
class RambleReview:
    profile: DomainProfile
    scheme: Scheme
    transcript: TranscriptFixture

    def _day(self, key: str) -> str:
        return self.transcript.turns[key].session.day

    def _statement(self, row: Candidate, day: str) -> Statement:
        qualifiers = {"project": row.project}
        if row.stance is not None:
            qualifiers.update(
                {
                    "stance": row.stance,
                    "session": self.transcript.turns[row.turns[0]].session.source_id,
                }
            )
        next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        return bind(
            self.profile,
            "ramble",
            Claim(
                row.subject,
                row.property,
                row.value,
                [self.transcript.turns[key].reference for key in row.turns],
                qualifiers,
                row.effective,
                event_time=(day, next_day),
            ),
        )

    def candidates(self) -> dict[str, Statement]:
        return {
            row.name: self._statement(row, max(self._day(key) for key in row.turns))
            for row in CANDIDATES
        }

    def objects(self, through: str) -> list[ProducerObject]:
        return [
            producer_object(
                key,
                kind,
                label,
                [
                    self.transcript.turns[turn].reference
                    for turn in refs
                    if self._day(turn) <= through
                ],
            )
            for key, kind, label, refs in OBJECTS
            if any(self._day(turn) <= through for turn in refs)
        ]

    def uncited_candidate(self) -> dict[str, object]:
        template = bind(
            self.profile,
            "ramble",
            Claim(
                CHOICE,
                "chooses",
                obj(PULSE),
                [self.transcript.turns["first-choice"].reference],
                {"project": "alpha"},
                method="model-suggestion",
                agent="model:planted",
            ),
        )
        return {**template.model_dump(mode="json"), "evidence": []}

    def build(self, through: str = LATER_DAY, *, reverse: bool = False) -> StatementReport:
        statements = self.candidates()
        merge = make_identity("Ana", [ANA, ANA_K])
        decisions = [
            decide(
                statements[row.name].statement_id,
                "accepted",
                max(self._day(key) for key in row.turns),
                "Checked against the original turn.",
            )
            for row in CANDIDATES
            if row.name != "alternative"
        ]
        decisions.extend(
            (
                decide(
                    statements["first-choice"].statement_id,
                    "superseded",
                    f"{LATER_DAY}T12:00:00+00:00",
                    "The follow-up explicitly replaces the kickoff choice.",
                    superseded_by=statements["replacement"].statement_id,
                ),
                decide(
                    merge.identity_id,
                    "rejected",
                    FIRST_DAY,
                    "Two different speakers share the name.",
                ),
            )
        )
        # Recorded in time order, so the decisions up to a day are a prefix of the log.
        recorded = chained(sorted(decisions, key=lambda row: row.decided_at))
        active: list[Statement | dict[str, object]] = [
            statements[row.name]
            for row in CANDIDATES
            if max(self._day(key) for key in row.turns) <= through
        ]
        if through >= LATER_DAY:
            active.append(self.uncited_candidate())
        ordered = reversed if reverse else iter
        return build_statement_set(
            self.profile,
            ordered(self.objects(through)),
            ordered(active),
            schemes=[self.scheme],
            identities=[merge],
            decisions=ordered([row for row in recorded if row.decided_at[:10] <= through]),
        )
