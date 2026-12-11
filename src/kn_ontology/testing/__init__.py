"""Synthetic Markdown and a reference scheme for exercising an installed library."""

from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document
from kn_ontology.testing.planted import (
    planted_revised_source,
    planted_second_source,
    planted_source,
)
from kn_ontology.testing.schemes import planted_reference_scheme, scheme_manifest

__all__ = [
    "MemoryEvidenceSource",
    "markdown_document",
    "planted_reference_scheme",
    "planted_revised_source",
    "planted_second_source",
    "planted_source",
    "scheme_manifest",
]
