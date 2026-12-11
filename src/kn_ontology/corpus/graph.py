"""Group published source concepts by pinned reference identity or explicit review."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from kn_ontology.contracts.corpus_graph import (
    CorpusBook,
    CorpusDecision,
    CorpusHub,
    CorpusKnowledgeGraph,
    CorpusMembership,
    CorpusReference,
)
from kn_ontology.contracts.ontology import BookOntology, Concept
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings
from kn_ontology.port import VaultConventions, source_citation
from kn_ontology.vault.metadata import concept_paths
from kn_ontology.vault.notes import display


@dataclass(frozen=True, slots=True)
class BookPublication:
    """One source's concepts, note paths, mappings, and its producer's citation, if any."""

    book: CorpusBook
    concepts: dict[str, Concept]
    notes: dict[str, str]
    alignment: BookTaxonomyMappings | None
    citation: str | None = None


def book_publication(
    book: CorpusBook,
    ontology: BookOntology,
    alignment: BookTaxonomyMappings | None,
    vault: VaultConventions,
    where: str,
    *,
    citation: str | None = None,
) -> BookPublication:
    """One rendered source's records, refused when they disagree; ``where`` names it in errors.

    The ``citation`` is display metadata for hub notes and never decides a grouping.
    """
    concepts = {row.concept_id: row for row in ontology.concepts}
    if ontology.source_sha256 != book.source_sha256 or (
        alignment is not None and alignment.source_sha256 != book.source_sha256
    ):
        raise ValueError(f"ontology or mappings belong to a different source PDF: {where}")
    if alignment is not None and any(row.concept_id not in concepts for row in alignment.mappings):
        raise ValueError(f"taxonomy mappings name an unknown book concept: {where}")
    paths = concept_paths(ontology.concepts, vault)
    return BookPublication(book, concepts, paths, alignment, source_citation(citation))


def group_corpus(
    publications: Sequence[BookPublication], decisions: Sequence[CorpusDecision] = ()
) -> CorpusKnowledgeGraph:
    """Build deterministic groups. Each membership keeps its original concept and evidence."""
    ordered = sorted(publications, key=lambda row: row.book.slug)
    books = [row.book for row in ordered]
    by_sha = {row.book.source_sha256: row for row in ordered}
    hubs = _reference_hubs(ordered) + [_review_hub(row, by_sha) for row in decisions]
    return CorpusKnowledgeGraph(books=books, hubs=sorted(hubs, key=lambda hub: hub.hub_id))


def _reference_hubs(publications: Sequence[BookPublication]) -> list[CorpusHub]:
    groups: dict[str, list[CorpusMembership]] = defaultdict(list)
    targets: dict[str, CorpusReference] = {}
    labels: dict[str, set[str]] = defaultdict(set)
    for publication in publications:
        alignment = publication.alignment
        if alignment is None:
            continue
        schemes = {scheme.scheme_id: scheme for scheme in alignment.schemes}
        for row in alignment.mappings:
            if row.state != "accepted":
                continue
            scheme = schemes[row.scheme_id]
            target = CorpusReference(
                scheme_id=scheme.scheme_id,
                publisher=scheme.publisher,
                edition=scheme.edition,
                sha256=scheme.sha256,
                reference_id=row.reference_id,
            )
            hub_id = (
                "reference-" + hashlib.sha256(target.model_dump_json().encode("utf-8")).hexdigest()
            )
            targets[hub_id] = target
            labels[hub_id].add(row.reference_label)
            concept = publication.concepts[row.concept_id]
            groups[hub_id].append(
                CorpusMembership(
                    source_sha256=publication.book.source_sha256,
                    concept_id=row.concept_id,
                    label=display(concept),
                    note=publication.notes[row.concept_id],
                    evidence=row.evidence,
                    mapping_id=row.mapping_id,
                    relation=row.kind,
                )
            )
    return [
        CorpusHub(
            hub_id=hub_id,
            label=min(labels[hub_id]),
            reference=targets[hub_id],
            members=sorted(members, key=_membership_key),
        )
        for hub_id, members in groups.items()
        if len({row.source_sha256 for row in members}) > 1
    ]


def _membership_key(row: CorpusMembership) -> tuple[str, str, str]:
    return row.source_sha256, row.concept_id, row.mapping_id or ""


def _review_hub(decision: CorpusDecision, books: dict[str, BookPublication]) -> CorpusHub:
    ordered = sorted(decision.members, key=lambda row: (row.source_sha256, row.concept_id))
    members: list[CorpusMembership] = []
    for row in ordered:
        publication = books.get(row.source_sha256)
        if publication is None or row.concept_id not in publication.concepts:
            raise ValueError(
                f"corpus decision {decision.decision_id} names an unknown book concept"
            )
        concept = publication.concepts[row.concept_id]
        members.append(
            CorpusMembership(
                source_sha256=row.source_sha256,
                concept_id=row.concept_id,
                label=display(concept),
                note=publication.notes[row.concept_id],
                evidence=concept.evidence,
            )
        )
    return CorpusHub(
        hub_id=f"review-{decision.decision_id}",
        label=decision.label,
        decision=decision.model_copy(update={"members": ordered}),
        members=members,
    )


def hub_citations(hub: CorpusHub, publications: Sequence[BookPublication]) -> list[str]:
    """A hub note's ``citations``: each member source's citation once, in member order.

    Two sources with equal citations are listed twice; a source without one is left out.
    """
    by_sha = {row.book.source_sha256: row.citation for row in publications}
    sources = dict.fromkeys(row.source_sha256 for row in hub.members)
    return [cited for sha in sources if (cited := by_sha.get(sha)) is not None]


def corpus_graph_bytes(record: CorpusKnowledgeGraph) -> bytes:
    return (json.dumps(record.model_dump(mode="json"), indent=2, sort_keys=True) + "\n").encode(
        "ascii"
    )
