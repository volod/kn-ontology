"""kn-ontology allocations: one immutable recipe for each content-keyed record family."""

import json

from kn_ontology.contracts.key_registry import Kind, Member, Negative, Positive, Registry, Value

from ._families import KINDS as FAMILY_KINDS
from ._records import KINDS as RECORD_KINDS

_SOURCE = "b763a4d1a88d6e9f5f70aa5f94bd8ff40c49c23669c0bcafa5d023d7c9320d76"
_A = "c-0017d8bcaf008c89bc3c23e49219a61d"
_B = "c-001437c6dadb80b784534dafcfeb3ade"
_STRING = Value(type="string")
_DIGEST = Value(type="digest")
_CONCEPT = Value(type="reference", accepts=("c",))


def _field(name: str, field_id: str, value: Value = _STRING, *, required: bool = True) -> Member:
    return Member(name=name, field_id=field_id, value=value, required=required)


def _kind(
    code: int,
    label: str,
    meaning: str,
    members: tuple[Member, ...],
    example: dict[str, object],
    key: str,
) -> Kind:
    raw = json.dumps({"source_sha256": _SOURCE, **example}, sort_keys=True, separators=(",", ":"))
    return Kind(
        code=code,
        label=label,
        owner="kn-ontology",
        meaning=meaning,
        members=(_field("source_sha256", "ontology.source_sha256", _DIGEST), *members),
        positive=(Positive(raw=raw, key=key),),
        negative=(
            Negative(
                raw=json.dumps(example, sort_keys=True), category="absence.required", stage="Input"
            ),
        ),
    )


CORE = Registry(
    kinds=(
        _kind(
            1,
            "c",
            "Printed concept in one source, distinguished by the immutable sense evidence digest.",
            (
                _field(
                    "label", "ontology.label", Value(type="string", normalizer="concept_label_v1")
                ),
                _field("sense", "ontology.sense", _DIGEST),
            ),
            {"label": "Perigee", "sense": "1" * 64},
            _A,
        ),
        _kind(
            2,
            "r",
            "Directed relationship between two concepts in one source.",
            (
                _field(
                    "kind",
                    "ontology.kind",
                    Value(type="string", choices=("broader", "part-of", "index-subentry")),
                ),
                _field("subject", "ontology.subject", _CONCEPT),
                _field("object", "ontology.object", _CONCEPT),
            ),
            {"kind": "broader", "subject": _A, "object": _B},
            "r-002ac23e69498ecc8a57c53079ecc6d2",
        ),
        _kind(
            3,
            "related",
            "Symmetric related concepts in one source.",
            (_field("ends", "ontology.ends", Value(type="set", item=_CONCEPT, count=2)),),
            {"ends": [_A, _B]},
            "related-0033e061fbf28ff89f832433da3d83fc",
        ),
        _kind(
            4,
            "q",
            "Review proposal for a printed claim in a source block.",
            (
                _field("kind", "ontology.kind"),
                _field("reason", "ontology.reason"),
                _field("method", "ontology.method"),
                _field("label", "ontology.label"),
                _field("relation", "ontology.relation", required=False),
                _field("subject", "ontology.subject"),
                _field("object", "ontology.object"),
                _field("block", "ontology.block"),
            ),
            {
                "kind": "alias",
                "reason": "ambiguous-alias",
                "method": "index",
                "label": "A",
                "subject": "",
                "object": "",
                "block": "p1",
            },
            "q-00465ce54f0f869bab87c18358abc2d4",
        ),
        *FAMILY_KINDS,
        *RECORD_KINDS,
    )
)
