"""Allocations 5 to 9: the default families' mappings, graph nodes, findings and hubs."""

from kn_ontology.contracts.key_registry import Kind

from ._recipe import DIGEST, INTEGER, choices, collection, field, kind, obj, ref

SOURCE = "b763a4d1a88d6e9f5f70aa5f94bd8ff40c49c23669c0bcafa5d023d7c9320d76"
CONCEPT = "c-0017d8bcaf008c89bc3c23e49219a61d"
MAPPING = "m-005bc9ab43318776a50da1ad7f11103d"
MAPPING_KINDS = ("exactMatch", "closeMatch", "broadMatch", "narrowMatch", "relatedMatch")
TERM_TYPES = (
    "concept",
    "parameter",
    "unit",
    "symbol",
    "acronym",
    "organization",
    "mission",
    "spacecraft",
    "system",
    "standard",
)
_EDITION = (
    field("scheme_id", "taxonomy.scheme.scheme_id"),
    field("publisher", "taxonomy.scheme.publisher"),
    field("edition", "taxonomy.scheme.edition"),
    field("sha256", "taxonomy.scheme.sha256", DIGEST),
)
_EXAMPLE_EDITION = {
    "edition": "1",
    "publisher": "Example",
    "scheme_id": "planted",
    "sha256": SOURCE,
}

KINDS: tuple[Kind, ...] = (
    kind(
        5,
        "m",
        "Directional mapping from one concept to a concept of one pinned scheme edition, scoped "
        "by the digest of its exact supporting text. The score never identifies it.",
        (
            field("concept", "taxonomy.concept_id", ref("c")),
            field(
                "scheme",
                "taxonomy.scheme",
                obj(
                    *_EDITION,
                    field(
                        "verification",
                        "taxonomy.scheme.verification",
                        choices("verified", "unverified"),
                    ),
                ),
            ),
            field("reference_id", "taxonomy.reference_id"),
            field("kind", "taxonomy.kind", choices(*MAPPING_KINDS)),
            field("method", "taxonomy.method"),
            field("support", "taxonomy.support_sha256", DIGEST),
        ),
        {
            "concept": CONCEPT,
            "kind": "exactMatch",
            "method": "label",
            "reference_id": "S1",
            "scheme": {**_EXAMPLE_EDITION, "verification": "verified"},
            "support": "2" * 64,
        },
        MAPPING,
    ),
    kind(
        6,
        "entity",
        "Typed term of one source with the printed expansion or definition it carries.",
        (
            field("source_sha256", "graph.source_sha256", DIGEST),
            field("term_type", "graph.term_type", choices(*TERM_TYPES)),
            field("label", "graph.label"),
            field("definition", "graph.definition"),
        ),
        {
            "definition": "Acquisition of signal",
            "label": "AOS",
            "source_sha256": SOURCE,
            "term_type": "acronym",
        },
        "entity-0068ddf4c25e816692a5b078c80e3b03",
    ),
    kind(
        7,
        "refc",
        "Concept of a reference scheme, by scheme ID and the scheme's own concept identifier.",
        (
            field("scheme_id", "graph.reference.scheme_id"),
            field("reference_id", "graph.reference.reference_id"),
        ),
        {"reference_id": "S1", "scheme_id": "planted"},
        "refc-007b121bec9080c9b15242975b9e969c",
    ),
    kind(
        8,
        "lex",
        "Advisory lexicon finding over the readable text of one source.",
        (
            field("source_sha256", "lexicon.source_sha256", DIGEST),
            field("reason", "lexicon.reason"),
            field("observed", "lexicon.observed"),
            field("expected", "lexicon.expected"),
            field("target_page", "lexicon.target_page", INTEGER, required=False),
            field("context", "lexicon.context_digest", DIGEST, required=False),
            field("confusion", "lexicon.confusion", required=False),
            field("mapping", "lexicon.mapping_id", ref("m"), required=False),
            field(
                "evidence",
                "lexicon.evidence",
                collection(
                    "array",
                    obj(field("span", "lexicon.evidence.span"), field("text", "lexicon.text")),
                ),
            ),
        ),
        {
            "evidence": [{"span": "passage", "text": "Pu1se"}],
            "expected": "Pulse",
            "observed": "Pu1se",
            "reason": "near-miss",
            "source_sha256": SOURCE,
        },
        "lex-008625bc10c984d483f4ee5a650ddcb7",
    ),
    kind(
        9,
        "hub",
        "Cross-source hub of the concepts mapped to one concept of one pinned scheme edition.",
        (
            field("scheme", "corpus.reference.scheme", obj(*_EDITION)),
            field("reference_id", "corpus.reference.reference_id"),
        ),
        {"reference_id": "S1", "scheme": _EXAMPLE_EDITION},
        "hub-009a848d905e85a9a8c22b951244085c",
    ),
)
