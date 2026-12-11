"""The evaluation protocol, fixed before scoring either split."""

from typing import Final

from kn_ontology.maps.retrieval import (
    GRAPH_SLOTS,
    MAX_EDGES,
    MAX_HOPS,
    MAX_NODES,
    MAX_ROOTS,
    PASSAGE_LIMIT,
    SEED_HITS,
)

WARMUP_ROUNDS: Final = 5
TIMED_ROUNDS: Final = 50
P95_CEILING_NS: Final = 5_000_000
P95_OVERHEAD_NS: Final = 3_000_000

PROTOCOL = {
    "version": 1,
    "k": PASSAGE_LIMIT,
    "graph_slots": GRAPH_SLOTS,
    "seed_hits": SEED_HITS,
    "max_roots": MAX_ROOTS,
    "max_hops": MAX_HOPS,
    "max_nodes": MAX_NODES,
    "max_edges": MAX_EDGES,
    "warmup_rounds": WARMUP_ROUNDS,
    "timed_rounds": TIMED_ROUNDS,
    "heldout_p95_ceiling_ns": P95_CEILING_NS,
    "heldout_p95_overhead_ceiling_ns": P95_OVERHEAD_NS,
    "decision": (
        "Adopt only if held-out macro recall and all-required rate both improve, every "
        "held-out single-hop question keeps all its baseline required spans, graph adds "
        "no invalid citations, and both held-out p95 ceilings pass."
    ),
}
