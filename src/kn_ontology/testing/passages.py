"""Two planted Markdown books and a plain-text source, with withheld material."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.contracts.passages import PassageAlias, PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import ProvenanceEntry, SourceSnapshot
from kn_ontology.ontology.claims import Claims
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document
from kn_ontology.testing.snapshots import publication_input

PULSE = "planted:pulse-book"
THERMAL = "planted:thermal-book"
NOTES = "planted:field-notes"
WITHHELD = "planted:restricted-book"
MISSING = "planted:missing-notes"
PULSE_ALIASES = (
    "d\u00e9tecteur d'impulsions",
    "\u0456\u043c\u043f\u0443\u043b\u044c\u0441\u043d\u0438\u0439 \u0434\u0430\u0442\u0447\u0438\u043a",
)
WITHHELD_TOKEN = "restrictedreading"
WITHHELD_ALIAS = "restrictedalias"
_BOOK_ARTIFACT = "passages/instruments.md"
_TEXT_ARTIFACT = "field.txt"
_ROOT = ("instruments",)
_CALIBRATION = (*_ROOT, "calibration")
_NORMALIZATION = ProvenanceEntry(kind="extractor", name="planted-alias-table", version="1")
_PULSE_INTRO = "The pulse probe records a signal."
_THERMAL_INTRO = "A thermal probe measures heat."
_TROUBLE = "The oscillator drifts at startup."
_FRENCH_NOTE = "Le caf\u00e9 refroidit rapidement."
_ENGLISH_NOTE = "A probe warning arrived before noon."


@dataclass(frozen=True, slots=True)
class PassageFixture:
    documents: tuple[SourceInput, ...]
    specs: tuple[tuple[str, tuple[PassageSpec, ...]], ...]

    def scope(self, snapshot: SourceSnapshot, *, missing: bool = False) -> list[SourcePassages]:
        revisions = {row.source_id: row.revision_id for row in snapshot.sources}
        scope = [
            SourcePassages(source_id=source, revision_id=revisions[source], passages=specs)
            for source, specs in self.specs
        ]
        if missing:
            scope.append(SourcePassages(source_id=MISSING))
        return scope


def planted_passages(*, revised: bool = False) -> PassageFixture:
    setting = "Gain is set to three." if revised else "Gain is set to two."
    header = "# Instruments\n\n"
    pulse = (
        header + ("An added foreword.\n\n" if revised else "") + f"{_PULSE_INTRO}\n\n"
        f"## Calibration\nSensor\n{setting}\n\n"
        f"### Troubleshooting\n{_TROUBLE}\n\n## Restricted\n{WITHHELD_TOKEN} pulse probe.\n"
    )
    thermal = f"{header}{_THERMAL_INTRO}\n\n## Calibration\nSensor\nHeat changes resistance.\n"
    notes = f"{_FRENCH_NOTE}\n{_ENGLISH_NOTE}\n"
    aliases = tuple(
        PassageAlias(label=label, language=language, normalization=_NORMALIZATION)
        for label, language in zip(PULSE_ALIASES, ("fr", "uk"), strict=True)
    )
    return PassageFixture(
        documents=(
            _book(PULSE, pulse),
            _book(THERMAL, thermal),
            SourceInput(NOTES, (SourceArtifact(_TEXT_ARTIFACT, notes.encode("utf-8")),)),
            _book(WITHHELD, f"{header}Sensor pulse probe {WITHHELD_TOKEN}.\n"),
        ),
        specs=(
            (
                PULSE,
                (
                    _book_spec(pulse, _PULSE_INTRO, "intro", 0, _ROOT, aliases=aliases),
                    _book_spec(pulse, "Sensor", "label", 1, _CALIBRATION),
                    _book_spec(pulse, setting, "setting", 2, _CALIBRATION),
                    _book_spec(pulse, _TROUBLE, "trouble", 3, (*_CALIBRATION, "troubleshooting")),
                ),
            ),
            (
                THERMAL,
                (
                    _book_spec(thermal, _THERMAL_INTRO, "intro", 0, _ROOT),
                    _book_spec(thermal, "Sensor", "label", 1, _CALIBRATION),
                ),
            ),
            (
                NOTES,
                (
                    _note_spec(notes, _FRENCH_NOTE, "cafe", 0, "fr"),
                    _note_spec(notes, _ENGLISH_NOTE, "warning", 1, "en"),
                ),
            ),
        ),
    )


def withheld_span(snapshot: SourceSnapshot, fixture: PassageFixture) -> SourcePassages:
    """Grant one extra span in the pulse book to test cache reuse after narrowing scope."""
    pulse = next(row for row in fixture.scope(snapshot) if row.source_id == PULSE)
    book = next(row for row in fixture.documents if row.source_id == PULSE)
    artifact = next(row for row in book.artifacts if row.path == _BOOK_ARTIFACT)
    spec = _book_spec(
        artifact.data.decode("utf-8"),
        f"{WITHHELD_TOKEN} pulse probe.",
        "restricted",
        4,
        (*_ROOT, "restricted"),
        aliases=(PassageAlias(label=WITHHELD_ALIAS, language="en", normalization=_NORMALIZATION),),
    )
    return pulse.model_copy(update={"passages": (*pulse.passages, spec)})


def reverse_scope(scope: Sequence[SourcePassages]) -> list[SourcePassages]:
    return [
        row.model_copy(
            update={
                "passages": tuple(
                    spec.model_copy(update={"aliases": spec.aliases[::-1]})
                    for spec in reversed(row.passages)
                ),
            }
        )
        for row in reversed(scope)
    ]


def reverse_documents(documents: Sequence[SourceInput]) -> list[SourceInput]:
    return [replace(row, artifacts=row.artifacts[::-1]) for row in reversed(documents)]


def _book(source: str, text: str) -> SourceInput:
    document = markdown_document("instruments.md", text)
    return publication_input(source, MemoryEvidenceSource.from_documents(document), Claims())


def _book_spec(
    text: str,
    span: str,
    key: str,
    ordinal: int,
    sections: tuple[str, ...],
    *,
    aliases: tuple[PassageAlias, ...] = (),
) -> PassageSpec:
    start = text.index(span)
    return PassageSpec(
        document_id="instruments",
        section_path=sections,
        key=key,
        ordinal=ordinal,
        language="en",
        aliases=aliases,
        artifact=_BOOK_ARTIFACT,
        selector=TextSelector(
            kind="text",
            char_start=start,
            char_end=start + len(span),
            locators=[
                PageLocator(kind="page", page=1, block_id=key),
                NoteLocator(kind="note", file="instruments.md", anchor=key),
            ],
        ),
    )


def _note_spec(text: str, span: str, key: str, ordinal: int, language: str) -> PassageSpec:
    start = text.index(span)
    return PassageSpec(
        document_id="field-notes",
        key=key,
        ordinal=ordinal,
        language=language,
        artifact=_TEXT_ARTIFACT,
        selector=TextSelector(kind="text", char_start=start, char_end=start + len(span)),
    )
