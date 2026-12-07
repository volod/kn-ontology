"""Propose mappings from current source evidence and apply the recorded verdicts."""

from kn_ontology.contracts.ontology import BookOntology
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings, MappingDecision
from kn_ontology.contracts.term_candidates import BookTermCandidates
from kn_ontology.port import EvidenceSource
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.taxonomy.match import propose_mappings
from kn_ontology.taxonomy.terms import BookTerms


def align(
    source: EvidenceSource,
    book: BookOntology,
    candidates: BookTermCandidates,
    schemes: list[Scheme],
    decisions: dict[str, MappingDecision],
) -> BookTaxonomyMappings:
    """Every proposal for ``schemes``; a mapping with a recorded verdict carries it as state."""
    terms = BookTerms(source, candidates)
    proposals = [row for scheme in schemes for row in propose_mappings(book, terms, scheme)]
    return BookTaxonomyMappings(
        source_sha256=book.source_sha256,
        schemes=[item.metadata for item in schemes],
        mappings=[
            row.model_copy(update={"state": decisions[row.mapping_id]})
            if row.mapping_id in decisions
            else row
            for row in proposals
        ],
    )
