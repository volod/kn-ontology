"""What a producer supplies to the ontology core. Nothing crosses this port as a producer type.

- An **evidence source** gives the documents (`SourceDoc`, with the spans that are not evidence)
  and the language of their text. Its **page links** say how a reader opens a cited source page
  and where an index locator's printed page leads.
- **Vault conventions** are the names the core's notes share with the producer's own vault: the
  slug function, the home note, and how an unresolved-reading token reads on a note.
- A **review store** holds recorded verdicts, such as mapping decisions, and the lock that
  serializes them. The producer owns where they live.
- A **confusion class** names the recognition confusion a one-character substitution matches,
  when the producer has such classes; the lexicon cross-check is advisory without one.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from kn_ontology.contracts.ontology import IndexLocator
from kn_ontology.ontology.documents import SourceDoc

# ``(label, observed, index)`` -> the class of substituting ``observed[index]`` for
# ``label[index]``, or None when the substitution is no known confusion.
ConfusionClass = Callable[[str, str, int], str | None]


class EvidenceSource(Protocol):
    """Every document of one source, keyed by the checksum the ids derive from."""

    @property
    def source_sha256(self) -> str: ...

    @property
    def docs(self) -> Sequence[SourceDoc]: ...

    def language(self) -> str:
        """The BCP 47 tag of the documents' text, or ``und``."""
        ...


class PageLinks(Protocol):
    """How a note links a cited source page and an index locator's printed page."""

    def page_label(self, pdf_page: int) -> str:
        """The page's printed label, as a reader names it."""
        ...

    def index_place(self, locator: IndexLocator, up: str) -> str:
        """The words and links after `index cites p. N, ` on a note ``up`` below the root."""
        ...


class VaultConventions(Protocol):
    """Names the core's notes share with the producer's vault."""

    @property
    def home_note(self) -> str: ...

    def slug(self, text: str) -> str:
        """Lowercase ASCII words joined by hyphens; empty when nothing survives."""
        ...

    def shown(self, text: str) -> str:
        """Printed text with each unresolved-reading token shown as a plain flag."""
        ...


class ReviewStore(Protocol):
    """Recorded verdicts by record name, and the lock a writer holds around them."""

    def read(self, name: str) -> bytes | None:
        """The record's bytes, or None when nothing was recorded yet."""
        ...

    def write(self, name: str, text: str) -> None:
        """Replace the record atomically; an unchanged record is left untouched."""
        ...

    def lock(self) -> AbstractContextManager[None]: ...
