"""Allocations 10 to 21: snapshots, references, statements, review, passages, maps, coverage."""

from kn_ontology.contracts.key_registry import Kind

from ._families import SOURCE
from ._recipe import (
    BOOLEAN,
    DECIMAL,
    DIGEST,
    INTEGER,
    LARGE_INTEGER,
    STRING,
    WHEN,
    choices,
    collection,
    field,
    kind,
    obj,
    ref,
    union,
)

REVISION = "rev-00a913118be38d768c9619938978bae4"
SNAPSHOT = "snap-00b857ec13d784c08cf16fc50ad28a83"
REFERENCE = "ref-00cc932342588c2c8250084cbbdb3671"
STATEMENT = "st-00d90768acb182c48748c19a8a61e2e3"
OTHER_STATEMENT = "st-00d5e618773b8e639c1750e8533fd163"
PASSAGE = "pass-011973cb1167829db6f1fc7ebd0630d8"
NODE_KINDS = (
    "concept",
    "member",
    "alignment",
    "literal",
    "source",
    "document",
    "section",
    "passage",
)
VERDICTS = ("accepted", "rejected", "superseded")
_INTERVAL = obj(
    field("start", "statement.interval.start", WHEN, required=False),
    field("end", "statement.interval.end", WHEN, required=False),
)
_LOCATOR = union(
    field(
        "page",
        "anchor.locator.page",
        obj(field("page", "anchor.page", INTEGER), field("block_id", "anchor.block_id")),
    ),
    field(
        "note",
        "anchor.locator.note",
        obj(field("file", "anchor.file"), field("anchor", "anchor.anchor")),
    ),
)
_TEXT = obj(
    field("char_start", "anchor.char_start", INTEGER),
    field("char_end", "anchor.char_end", INTEGER),
    field("locators", "anchor.locators", collection("set", _LOCATOR), required=False),
)
# Exact media fractions can exceed 2**53, so ticks and timebase enter as large integers.
_MEDIA = obj(
    field("stream", "anchor.stream"),
    field(
        "timebase",
        "anchor.timebase",
        obj(
            field("numerator", "anchor.numerator", LARGE_INTEGER),
            field("denominator", "anchor.denominator", LARGE_INTEGER),
        ),
    ),
    field("start", "anchor.start", LARGE_INTEGER),
    field("end", "anchor.end", LARGE_INTEGER),
)
_RECORD = obj(field("key", "anchor.key"), field("field", "anchor.field", required=False))
_LITERAL = union(
    field("string", "statement.literal.string"),
    field("boolean", "statement.literal.boolean", BOOLEAN),
    field("integer", "statement.literal.integer", INTEGER),
    field("decimal", "statement.literal.decimal", DECIMAL),
)
_VALUE = union(
    field("object", "statement.value.object_id"),
    field(
        "literal",
        "statement.value.literal",
        obj(
            field("value", "statement.literal.value", _LITERAL),
            field("unit", "statement.literal.unit", required=False),
        ),
    ),
)
_PROFILE = obj(
    field("namespace", "statement.profile.namespace"),
    field("version", "statement.profile.version"),
    field("sha256", "statement.profile.sha256", DIGEST),
)
_PROVENANCE = obj(
    field("producer", "statement.provenance.producer"),
    field("method", "statement.provenance.method"),
    field("agent", "statement.provenance.agent", required=False),
)
_TIME = {"type": "instant", "value": "2026-12-20T10:00:00Z"}

KINDS: tuple[Kind, ...] = (
    kind(
        10,
        "rev",
        "One source's revision of exact artifact content; equal content of two sources differs.",
        (
            field("source_id", "snapshot.source_id"),
            field("content", "snapshot.content_sha256", DIGEST),
        ),
        {"content": SOURCE, "source_id": "example:pulse"},
        REVISION,
    ),
    kind(
        11,
        "snap",
        "Snapshot manifest of one collection after its base, by the digest of every other field.",
        (
            field("collection", "snapshot.collection"),
            field("base", "snapshot.base", ref("snap"), required=False),
            field("manifest", "snapshot.manifest_sha256", DIGEST),
        ),
        {"collection": "example:books", "manifest": "3" * 64},
        SNAPSHOT,
    ),
    kind(
        12,
        "ref",
        "Selector inside one artifact of one source revision, pinned by the artifact digest.",
        (
            field("source_id", "anchor.source_id"),
            field("revision", "anchor.revision_id", ref("rev")),
            field("artifact", "anchor.artifact"),
            field("artifact_sha256", "anchor.artifact_sha256", DIGEST),
            field(
                "selector",
                "anchor.selector",
                union(
                    field("text", "anchor.selector.text", _TEXT),
                    field("media", "anchor.selector.media", _MEDIA),
                    field("record", "anchor.selector.record", _RECORD),
                ),
            ),
        ),
        {
            "artifact": "pulse.md",
            "artifact_sha256": SOURCE,
            "revision": REVISION,
            "selector": {"type": "text", "value": {"char_end": 5, "char_start": 0}},
            "source_id": "example:pulse",
        },
        REFERENCE,
    ),
    kind(
        13,
        "st",
        "Qualified statement under one profile, with its evidence references and provenance.",
        (
            field("profile", "statement.profile", _PROFILE),
            field("subject", "statement.subject"),
            field("property", "statement.property"),
            field("value", "statement.value", _VALUE),
            field(
                "qualifiers",
                "statement.qualifiers",
                collection(
                    "set",
                    obj(
                        field("name", "statement.qualifier.name"),
                        field("value", "statement.qualifier.value"),
                    ),
                ),
            ),
            field("effective", "statement.effective", _INTERVAL, required=False),
            field("event_time", "statement.event_time", _INTERVAL, required=False),
            field("recorded_at", "statement.recorded_at", WHEN, required=False),
            field("evidence", "statement.evidence", collection("set", ref("ref"))),
            field("provenance", "statement.provenance", _PROVENANCE),
        ),
        {
            "evidence": [REFERENCE],
            "profile": {"namespace": "example", "sha256": SOURCE, "version": "1.0.0"},
            "property": "kind",
            "provenance": {"method": "fixture", "producer": "example"},
            "qualifiers": [],
            "subject": "example:probe",
            "value": {"type": "object", "value": "example:sensor"},
        },
        STATEMENT,
    ),
    kind(
        14,
        "idn",
        "Distinct producer objects proposed as one identity, by mapping or for review.",
        (
            field("label", "statement.identity.label"),
            field("basis", "statement.identity.basis", choices("mapping", "review")),
            field("members", "statement.identity.members", collection("set", STRING)),
            field(
                "reference",
                "statement.identity.reference",
                obj(
                    field("scheme_id", "statement.identity.scheme_id"),
                    field("reference_id", "statement.identity.reference_id"),
                ),
                required=False,
            ),
        ),
        {"basis": "review", "label": "Sensor", "members": ["example:a", "example:b"]},
        "idn-00e6c210a89f8b2e81e28dcfa61bc198",
    ),
    kind(
        15,
        "dec",
        "Review verdict on a statement or identity proposal after its causal predecessor.",
        (
            field("target", "statement.decision.target", ref("st", "idn")),
            field("verdict", "statement.decision.verdict", choices(*VERDICTS)),
            field("superseded_by", "statement.decision.superseded_by", ref("st"), required=False),
            field("reviewer", "statement.decision.reviewer"),
            field("reason", "statement.decision.reason"),
            field("decided_at", "statement.decision.decided_at", WHEN),
            field("previous", "statement.decision.previous", ref("dec"), required=False),
        ),
        {
            "decided_at": _TIME,
            "reason": "checked",
            "reviewer": "curator",
            "target": STATEMENT,
            "verdict": "accepted",
        },
        "dec-00f3759040a18d91bd2cdfbca2913333",
    ),
    kind(
        16,
        "cf",
        "Two active statements whose exclusive values differ where both hold.",
        (
            field(
                "statements",
                "statement.conflict.statements",
                collection("set", ref("st"), count=2),
            ),
        ),
        {"statements": [STATEMENT, OTHER_STATEMENT]},
        "cf-010b7d9bea568ab7b4429d0056210e25",
    ),
    kind(
        17,
        "pass",
        "Logical passage by the producer's key within one source document.",
        (
            field("source_id", "passage.source_id"),
            field("document_id", "passage.document_id"),
            field("key", "passage.key"),
        ),
        {"document_id": "pulse.md", "key": "p1", "source_id": "example:pulse"},
        PASSAGE,
    ),
    kind(
        18,
        "prev",
        "Exact original text at one logical passage, by the SHA-256 of its UTF-8 bytes.",
        (
            field("passage", "passage.passage_id", ref("pass")),
            field("text", "passage.text_sha256", DIGEST),
        ),
        {"passage": PASSAGE, "text": SOURCE},
        "prev-0122687195d88e91ac636f4abe0864bb",
    ),
    kind(
        19,
        "node",
        "Knowledge-map node of one role and the logical identifiers or keys it projects.",
        (
            field("kind", "map.node.kind", choices(*NODE_KINDS)),
            field("parts", "map.node.parts", collection("array", STRING)),
        ),
        {"kind": "concept", "parts": ["example:sensor"]},
        "node-013b5d9780c38d9f90f5bb79c68946ec",
    ),
    kind(
        20,
        "edge",
        "Knowledge-map link between two nodes, or the projection of one statement.",
        (
            field(
                "basis",
                "map.edge.basis",
                union(
                    field(
                        "link",
                        "map.edge.link",
                        obj(
                            field("relation", "map.edge.relation"),
                            field("subject", "map.edge.subject", ref("node")),
                            field("object", "map.edge.object", ref("node")),
                        ),
                    ),
                    field("claim", "map.edge.statement", ref("st")),
                ),
            ),
        ),
        {"basis": {"type": "claim", "value": STATEMENT}},
        "edge-014bf353a00d80159be4118e51851440",
    ),
    kind(
        21,
        "cov",
        "Coverage finding of one expectation, by the digests of its evaluated basis and finding.",
        (
            field("snapshot", "coverage.snapshot_id", ref("snap")),
            field("expectation", "coverage.expectation_id"),
            field("basis", "coverage.basis_sha256", DIGEST),
            field("finding", "coverage.finding_sha256", DIGEST),
        ),
        {"basis": "4" * 64, "expectation": "defined", "finding": "5" * 64, "snapshot": SNAPSHOT},
        "cov-0152694abf1a8d60a6faa707adfe8afb",
    ),
)
