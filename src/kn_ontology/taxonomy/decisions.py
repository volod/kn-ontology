"""Persist evidence-scoped mapping verdicts in the producer's review store."""

from typing import Annotated

from pydantic import Field, TypeAdapter

from kn_ontology.contracts.taxonomy import MAPPING_ID_PATTERN, MappingDecision
from kn_ontology.port import ReviewStore

DECISIONS_NAME = "taxonomy-decisions.json"
_ADAPTER = TypeAdapter(dict[Annotated[str, Field(pattern=MAPPING_ID_PATTERN)], MappingDecision])


def read_decisions(store: ReviewStore) -> dict[str, MappingDecision]:
    raw = store.read(DECISIONS_NAME)
    return {} if raw is None else _ADAPTER.validate_json(raw)


def save_decision(store: ReviewStore, mapping_id: str, verdict: MappingDecision) -> None:
    """Record one verdict. Hold the store's lock, as the review that derives from it does."""
    decisions = read_decisions(store)
    if mapping_id in decisions:
        raise ValueError("this taxonomy mapping already has a decision")
    decisions[mapping_id] = verdict
    text = _ADAPTER.dump_json(dict(sorted(decisions.items())), indent=2).decode("ascii")
    store.write(DECISIONS_NAME, text + "\n")
