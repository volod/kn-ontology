"""Structural row types shared by projected references and knowledge graphs."""

from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import StrictRow

NodeLevel = Literal["book", "part", "chapter", "section", "subsection", "page-range"]


class ReferenceTarget(StrictRow):
    """The block a resolved citation names, as offsets in that block's document."""

    doc_id: str = Field(min_length=1)
    block_id: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)

    @model_validator(mode="after")
    def _span_is_forward(self) -> Self:
        if self.char_end <= self.char_start:
            raise ValueError("reference target span is empty")
        return self
