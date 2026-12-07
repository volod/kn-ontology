"""In-memory implementation of the document evidence port."""

import hashlib
import json
from dataclasses import dataclass

from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.ontology.documents import DocRole, Fragment, SourceDoc


@dataclass(frozen=True, slots=True)
class MemoryEvidenceSource:
    """Synthetic source with a stable identity and no document or recovery files."""

    source_sha256: str
    docs: tuple[SourceDoc, ...]
    language_tag: str = "en"

    @classmethod
    def from_documents(cls, *docs: SourceDoc, language_tag: str = "en") -> "MemoryEvidenceSource":
        encoded = json.dumps([(doc.doc_id, doc.role, doc.text) for doc in docs]).encode("ascii")
        return cls(hashlib.sha256(encoded).hexdigest(), docs, language_tag)

    def language(self) -> str:
        return self.language_tag


def markdown_document(
    doc_id: str,
    text: str,
    role: DocRole = "body",
    *,
    note: NoteLocator | None = None,
    page: PageLocator | None = None,
    markers: tuple[tuple[int, int], ...] = (),
    tainted: bool = False,
) -> SourceDoc:
    """Represent one Markdown passage and the optional producer evidence locators."""
    fragments = (Fragment(0, len(text), tainted, page=page, note=note),) if text else ()
    return SourceDoc(doc_id, doc_id, role, text, fragments, markers)
