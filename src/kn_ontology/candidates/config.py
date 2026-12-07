"""The candidate type filter and the operator's reference labels."""

import re
from collections.abc import Iterator
from typing import Self, get_args

from pydantic import Field, model_validator

from kn_ontology.contracts.base import StrictRow
from kn_ontology.contracts.term_candidates import TermType
from kn_ontology.ontology.claims import Span
from kn_ontology.ontology.terms import concept_key

TERM_TYPES: tuple[TermType, ...] = get_args(TermType)
_TOKEN = re.compile(r"[\w\u0300-\u036f]+|[^\w\s]")


class CandidateConfig(StrictRow):
    """Enable a subset of term types and provide exact reference labels with their types.

    A producer whose text carries unresolved-reading tokens refuses a label holding one by
    overriding `unprintable`.
    """

    enabled_types: list[TermType] = Field(default_factory=lambda: list(TERM_TYPES))
    gazetteer: dict[str, TermType] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _unique_inputs(self) -> Self:
        if len(set(self.enabled_types)) != len(self.enabled_types):
            raise ValueError("candidate types must be unique")
        keys = [concept_key(label) for label in self.gazetteer]
        if not all(keys) or any(self.unprintable(label) for label in self.gazetteer):
            raise ValueError("gazetteer labels must be nonempty printed terms")
        if len(set(keys)) != len(keys):
            raise ValueError("gazetteer labels must be unique after normalization")
        return self

    @classmethod
    def unprintable(cls, label: str) -> bool:
        """True for a label no printed term can match. The core refuses none of its own."""
        return False


class Gazetteer:
    """Match normalized reference labels against whole tokens with original offsets."""

    def __init__(self, labels: dict[str, TermType]) -> None:
        self.labels = {concept_key(label): kind for label, kind in labels.items()}
        self.sizes: dict[str, int] = {}
        self.lengths: dict[str, set[int]] = {}
        for key in self.labels:
            tokens = _TOKEN.findall(key)
            self.sizes[key] = len(tokens)
            self.lengths.setdefault(tokens[0], set()).add(len(tokens))

    def matches(self, span: Span) -> Iterator[tuple[Span, TermType]]:
        if not self.labels:
            return
        text = span.text
        tokens = list(_TOKEN.finditer(text))
        for index, token in enumerate(tokens):
            for size in sorted(self.lengths.get(concept_key(token.group()), ())):
                last = index + size - 1
                if last >= len(tokens):
                    continue
                start, end = token.start(), tokens[last].end()
                key = concept_key(text[start:end])
                if self.sizes.get(key) == size:
                    yield Span(span.doc, span.start + start, span.start + end), self.labels[key]
