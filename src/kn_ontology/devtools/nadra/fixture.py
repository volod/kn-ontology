"""Synthetic book publications, plain-text notes, and curator-supplied statements."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.contracts.passages import PassageSpec, SourcePassages
from kn_ontology.contracts.snapshot import SourceSnapshot
from kn_ontology.ontology.claims import Claims
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document
from kn_ontology.testing.snapshots import publication_input

COLLECTION = "nadra:pilot"
ORCHARD = "nadra:orchard-book"
TERRACE = "nadra:terrace-book"
FIELD = "nadra:field-notes"
TRIAL = "nadra:trial-log"
UNREADABLE_ARTIFACT = "passages/unreadable-page.txt"
type SpanKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class Document:
    source_id: str
    name: str
    citation: str
    passages: tuple[tuple[str, str, str], ...]

    @property
    def book(self) -> bool:
        return self.name.endswith(".md")

    @property
    def artifact(self) -> str:
        return f"passages/{self.name}" if self.book else self.name

    def input(self) -> SourceInput:
        body = "\n\n".join(text for _, _, text in self.passages) + "\n"
        if self.book:
            doc = markdown_document(self.name, body)
            publication = publication_input(
                self.source_id,
                MemoryEvidenceSource.from_documents(doc),
                Claims(),
                citation=self.citation,
            )
            if self.source_id == ORCHARD:
                return replace(
                    publication,
                    artifacts=(
                        *publication.artifacts,
                        SourceArtifact(UNREADABLE_ARTIFACT, b"\xff"),
                    ),
                )
            return publication
        return SourceInput(
            self.source_id, (SourceArtifact(self.artifact, body.encode("ascii")),), self.citation
        )

    def scope(self, revision_id: str) -> SourcePassages:
        specs = []
        offset = 0
        for ordinal, (section, key, text) in enumerate(self.passages):
            specs.append(
                PassageSpec(
                    document_id=self.name,
                    section_path=(section,),
                    key=key,
                    ordinal=ordinal,
                    language="en",
                    artifact=self.artifact,
                    selector=TextSelector(
                        kind="text",
                        char_start=offset,
                        char_end=offset + len(text),
                        locators=[
                            PageLocator(kind="page", page=ordinal + 1, block_id=key),
                            NoteLocator(kind="note", file=self.name, anchor=key),
                        ]
                        if self.book
                        else [],
                    ),
                )
            )
            offset += len(text) + 2
        return SourcePassages(
            source_id=self.source_id, revision_id=revision_id, passages=tuple(specs)
        )


BOOKS = (
    Document(
        ORCHARD,
        "orchard.md",
        "L. Alder, Dry Orchard Manual (2026)",
        (
            (
                "basins",
                "definition",
                "A mulch basin is a shallow ring of leaves around a tree that slows evaporation.",
            ),
            ("basins", "inspection", "Inspect the spill notch before filling a mulch basin."),
            ("records", "routine", "Record each mulch basin filling in the orchard notebook."),
            ("cover", "straw", "Loose straw shields the soil from sunlight."),
        ),
    ),
    Document(
        TERRACE,
        "terraces.md",
        "J. Rowan, Hillside Terrace Handbook (2026)",
        (
            (
                "collars",
                "local-term",
                "A leaf collar is a shallow ring of leaves around a tree that slows evaporation.",
            ),
            (
                "collars",
                "spillway",
                "On terraces, the leaf collar drains through a stone-lined outlet downhill.",
            ),
            ("maintenance", "clearing", "Clear silt from the stone-lined outlet after heavy rain."),
            ("trials", "comparison", "The nursery used uncovered pots for comparison."),
        ),
    ),
)
NOTES = Document(
    FIELD,
    "field.txt",
    "Orchard field notes, 2026-04-08",
    (
        (
            "trial",
            "gauge",
            "The crew marked one leaf collar and installed a flow gauge at its downstream outlet.",
        ),
        (
            "trial",
            "hypothesis",
            "The crew suspects the leaf collar reduces runoff. "
            "The notebook contains no paired measurements.",
        ),
        ("records", "forms", "Blank forms for salinity readings were filed with the plot maps."),
    ),
)
ADDITION = Document(
    TRIAL,
    "bucket-test.txt",
    "Orchard bucket-test log, 2026-04-09",
    (
        (
            "results",
            "verification",
            "The downstream flow gauge passed the bucket test. "
            "It recorded ten liters from a ten-liter pour.",
        ),
    ),
)
INITIAL = (*BOOKS, NOTES)
UPDATED = (*INITIAL, ADDITION)


def scope(snapshot: SourceSnapshot, documents: Sequence[Document]) -> tuple[SourcePassages, ...]:
    revisions = {row.source_id: row.revision_id for row in snapshot.sources}
    return tuple(row.scope(revisions[row.source_id]) for row in documents)
