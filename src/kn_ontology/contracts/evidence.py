"""Document spans with a closed set of optional producer locators."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import StrictRow

EvidenceRole = Literal["term", "definition", "alias", "statement", "cross-reference", "index-entry"]


class PageLocator(StrictRow):
    """A one-based page number and the producer's block ID on that page."""

    kind: Literal["page"]
    page: int = Field(ge=1)
    block_id: str = Field(min_length=1)


class NoteLocator(StrictRow):
    """The vault file and the anchor a reader can open."""

    kind: Literal["note"]
    file: str = Field(min_length=1)
    anchor: str = Field(min_length=1)


EvidenceLocator = Annotated[PageLocator | NoteLocator, Field(discriminator="kind")]


class EvidenceCore(StrictRow):
    """The required document span, independent of how a producer opens it."""

    role: EvidenceRole
    method: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)

    @model_validator(mode="after")
    def _span_is_forward(self) -> Self:
        if self.char_end <= self.char_start:
            raise ValueError("ontology evidence span is empty")
        return self


class EvidenceSpan(EvidenceCore):
    """Evidence in a source document, with up to one locator of each kind."""

    locators: list[EvidenceLocator] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def _unique_locators(self) -> Self:
        if len({item.kind for item in self.locators}) != len(self.locators):
            raise ValueError("evidence locators must have distinct kinds")
        return self

    @property
    def page(self) -> PageLocator | None:
        return next((item for item in self.locators if isinstance(item, PageLocator)), None)

    @property
    def note(self) -> NoteLocator | None:
        return next((item for item in self.locators if isinstance(item, NoteLocator)), None)

    @property
    def page_number(self) -> int:
        """The page's sort key, or zero for a span in an unpaginated document."""
        page = self.page
        return page.page if page is not None else 0

    @property
    def block_key(self) -> str:
        """A stable block identity, or the document identity for unlocated evidence."""
        page = self.page
        if page is not None:
            return page.block_id
        note = self.note
        return f"{note.file}#{note.anchor}" if note is not None else self.doc_id
