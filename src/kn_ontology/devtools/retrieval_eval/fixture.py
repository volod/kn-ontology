"""Publish the benchmark cases through the normal snapshot and map entry points."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from kn_ontology.anchors.resolve import EvidenceResolver
from kn_ontology.anchors.selectors import TextResolver
from kn_ontology.contracts.anchors import TextSelector, reference_id
from kn_ontology.contracts.passages import Passage, PassageAlias, PassageSpec, SourcePassages
from kn_ontology.contracts.profiles import DomainProfile, ObjectRange, ObjectType, PropertyType
from kn_ontology.contracts.snapshot import ProvenanceEntry, SourceSnapshot
from kn_ontology.contracts.statement_set import StatementSet
from kn_ontology.devtools.retrieval_eval.cases import CASES, Case, EvidenceKey, Snippet, Split
from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.passages.build import build_passage_catalog
from kn_ontology.profiles.build import build_statement_set
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing.statements import Claim, bind, decide, obj, producer_object

_ARTIFACT = "notes.txt"
_RELATION = "leads-to"
_PROFILE = DomainProfile(
    namespace="retrieval-fixture",
    version="1.0.0",
    label="Retrieval fixture",
    object_types=[ObjectType(name="concept", label="Concept")],
    properties=[
        PropertyType(
            name=_RELATION,
            label="Leads to",
            subject_types=["concept"],
            range=ObjectRange(kind="object", types=["concept"]),
        )
    ],
)
_ALIAS_PROVENANCE = ProvenanceEntry(kind="extractor", name="fixture-aliases", version="1")

_DISTRIBUTION = (
    "A blue folder holds the {term} minutes.",
    "Ask the desk for the {term} attendance list.",
    "The spare {term} binder went to storage.",
    "Mira filed a {term} travel receipt.",
    "The {term} mailing address changed.",
    "The {term} newsletter was printed on Tuesday.",
    "A {term} meeting was postponed last spring.",
    "File the {term} invoice in the accounts tray.",
    "The {term} calendar is on the noticeboard.",
    "The {term} volunteer roster has been archived.",
    "The {term} field trip starts at the west gate.",
    "The {term} badge has a blue stripe.",
)


@dataclass(frozen=True, slots=True)
class Question:
    name: str
    split: Split
    hops: int
    query: str
    required: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Fixture:
    projection: MapProjection
    resolver: EvidenceResolver
    questions: tuple[Question, ...]


def _source_id(case: Case, source: str) -> str:
    return f"eval:{case.name}-{source}"


def _groups(case: Case) -> dict[str, list[Snippet]]:
    groups: dict[str, list[Snippet]] = {}
    for row in case.snippets:
        groups.setdefault(row.source, []).append(row)
    distractors = [
        Snippet("d-admin", str(index), template.format(term=case.distractor_term))
        for index, template in enumerate(_DISTRIBUTION[: case.distractor_count])
    ]
    groups["d-admin"] = distractors
    return groups


def _source(case: Case, source: str, rows: Iterable[Snippet]) -> SourceInput:
    text = "".join(row.text + "\n" for row in rows)
    return SourceInput(
        _source_id(case, source),
        (SourceArtifact(_ARTIFACT, text.encode("utf-8")),),
        citation=f"Synthetic {case.name} notes, {source}",
    )


def _specs(rows: Iterable[Snippet]) -> tuple[PassageSpec, ...]:
    result: list[PassageSpec] = []
    start = 0
    for ordinal, row in enumerate(rows):
        end = start + len(row.text)
        aliases = (
            (PassageAlias(label=row.alias, language="fr", normalization=_ALIAS_PROVENANCE),)
            if row.alias
            else ()
        )
        result.append(
            PassageSpec(
                document_id="notes",
                key=row.key,
                ordinal=ordinal,
                language=row.language,
                aliases=aliases,
                artifact=_ARTIFACT,
                selector=TextSelector(kind="text", char_start=start, char_end=end),
            )
        )
        start = end + 1
    return tuple(result)


def _record(passages: dict[tuple[str, str], Passage]) -> StatementSet:
    objects = []
    statements = []
    decisions = []
    for case in CASES:

        def passage(key: EvidenceKey, case: Case = case) -> Passage:
            return passages[_source_id(case, key[0]), key[1]]

        concepts = {key for link in case.links for key in (link.subject, link.target)}
        for key in sorted(concepts):
            row = passage(key)
            objects.append(
                producer_object(
                    f"concept:{row.passage_id}",
                    "concept",
                    f"{case.name} {row.key}",
                    [row.reference],
                )
            )
        for link in case.links:
            statement = bind(
                _PROFILE,
                "retrieval-fixture",
                Claim(
                    f"concept:{passage(link.subject).passage_id}",
                    _RELATION,
                    obj(f"concept:{passage(link.target).passage_id}"),
                    [passage(link.evidence or link.subject).reference],
                ),
            )
            statements.append(statement)
            if link.accepted:
                decisions.append(
                    decide(statement.statement_id, "accepted", "2026-04-01", "Checked notes")
                )
    report = build_statement_set(_PROFILE, objects, statements, decisions=decisions)
    if report.diagnostics:
        raise ValueError(f"Invalid benchmark statements: {report.diagnostics}")
    return report.record


type Group = tuple[Case, str, list[Snippet]]


def _publish(
    root: Path, reverse: bool
) -> tuple[LocalSnapshotPublisher, SourceSnapshot, list[Group]]:
    grouped = [(case, source, rows) for case in CASES for source, rows in _groups(case).items()]
    if reverse:
        grouped.reverse()
    store = LocalSnapshotPublisher(root)
    snapshot = store.publish(
        "eval:retrieval-fixture", [_source(case, source, rows) for case, source, rows in grouped]
    )
    return store, snapshot, grouped


def _scope(
    snapshot: SourceSnapshot, grouped: Iterable[Group], *, include_withheld: bool
) -> list[SourcePassages]:
    revisions = {row.source_id: row.revision_id for row in snapshot.sources}
    scope = []
    for case, source, rows in grouped:
        identifier = _source_id(case, source)
        # Derive selectors from the full source before applying admission.
        allowed = {row.key for row in rows if include_withheld or not row.withheld}
        specs = tuple(spec for spec in _specs(rows) if spec.key in allowed)
        if specs:
            scope.append(
                SourcePassages(
                    source_id=identifier, revision_id=revisions[identifier], passages=specs
                )
            )
    return scope


def _questions(
    passages: dict[tuple[str, str], Passage], admitted: set[str]
) -> tuple[Question, ...]:
    questions = tuple(
        Question(
            case.name,
            case.split,
            case.hops,
            case.query,
            tuple(
                reference_id(passages[_source_id(case, source), key].reference)
                for source, key in case.required
            ),
        )
        for case in CASES
    )
    if len({row.name for row in questions}) != len(questions):
        raise ValueError("Benchmark questions must have unique IDs")
    for row in questions:
        refs = set(row.required)
        if len(refs) != len(row.required) or not refs <= admitted or len(refs) < row.hops:
            raise ValueError(f"Invalid benchmark required spans for {row.name}")
    return questions


def build_fixture(root: Path, *, reverse: bool = False) -> Fixture:
    store, snapshot, grouped = _publish(root, reverse)
    wide = build_passage_catalog(
        snapshot, store, _scope(snapshot, grouped, include_withheld=True), completeness="complete"
    )
    catalog = build_passage_catalog(
        snapshot, store, _scope(snapshot, grouped, include_withheld=False), completeness="complete"
    )
    if wide.diagnostics or catalog.diagnostics:
        raise ValueError("Benchmark corpus contains unreadable or missing passages")
    passages = {(part.source_id, row.key): row for part in wide.partitions for row in part.passages}
    admitted = {reference_id(row.reference) for part in catalog.partitions for row in part.passages}
    questions = _questions(passages, admitted)
    resolver = EvidenceResolver(
        [snapshot], store, {"text": TextResolver()}, lambda ref: reference_id(ref) in admitted
    )
    return Fixture(
        project_knowledge_maps(snapshot, catalog, _PROFILE, _record(passages)), resolver, questions
    )
