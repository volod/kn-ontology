"""The planted sources as snapshot inputs: each passage and the ontology record it yields."""

from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.layout import ONTOLOGY_RELATIVE
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import Claims
from kn_ontology.snapshot.build import SourceArtifact, SourceInput
from kn_ontology.testing.markdown import MemoryEvidenceSource
from kn_ontology.testing.planted import (
    planted_revised_source,
    planted_second_source,
    planted_source,
)

PLANTED_COLLECTION = "planted:corpus"
PRIMARY_SOURCE_ID = "planted:pulse"
SECONDARY_SOURCE_ID = "planted:thermal"
PASSAGES_DIRNAME = "passages"


def planted_snapshot_inputs(
    *, revised: bool = False, citations: dict[str, str] | None = None
) -> tuple[SourceInput, ...]:
    """Both planted publications; ``revised`` supplies the edited primary source."""
    cited = citations or {}
    primary = planted_revised_source() if revised else planted_source()
    return (
        publication_input(PRIMARY_SOURCE_ID, *primary, citation=cited.get(PRIMARY_SOURCE_ID)),
        publication_input(
            SECONDARY_SOURCE_ID,
            *planted_second_source(),
            citation=cited.get(SECONDARY_SOURCE_ID),
        ),
    )


def publication_input(
    source_id: str, source: MemoryEvidenceSource, claims: Claims, *, citation: str | None = None
) -> SourceInput:
    """One source's passages as UTF-8 Markdown and its ontology record's canonical bytes."""
    record = assemble_ontology(source, claims)
    passages = tuple(
        SourceArtifact(f"{PASSAGES_DIRNAME}/{doc.doc_id}", doc.text.encode("utf-8"))
        for doc in source.docs
    )
    ontology = SourceArtifact(ONTOLOGY_RELATIVE, json_bytes(record.model_dump(mode="json")))
    return SourceInput(source_id, (*passages, ontology), citation)
