"""References resolve to their planted evidence, and every failure is a distinct diagnostic."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from kn_ontology.anchors.resolve import (
    AccessPolicy,
    AnchorTarget,
    ArtifactReader,
    EvidenceResolver,
    SelectorResolver,
    anchors_bytes,
    diagnostics_bytes,
    read_reference,
)
from kn_ontology.anchors.selectors import TextResolver, text_reference
from kn_ontology.contracts.anchors import (
    AnchorDiagnostic,
    EvidenceAnchor,
    EvidenceReference,
    TextEvidence,
    reference_id,
)
from kn_ontology.contracts.snapshot import SourceRevision, SourceSnapshot
from kn_ontology.devtools.anchor_cases import EVIDENCE, PRIMARY_BODY, Case, planted_cases
from kn_ontology.devtools.anchor_resolution import publish_store
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.snapshot.build import SnapshotIntegrityError, build_snapshot
from kn_ontology.snapshot.publish import LocalSnapshotPublisher
from kn_ontology.testing import planted_revised_source
from kn_ontology.testing.anchors import planted_policy, planted_resolvers
from kn_ontology.testing.snapshots import PRIMARY_SOURCE_ID, planted_snapshot_inputs


@dataclass
class Store:
    history: list[SourceSnapshot]
    publisher: LocalSnapshotPublisher
    cases: dict[str, Case]

    def resolver(
        self,
        *,
        reader: ArtifactReader | None = None,
        resolvers: Mapping[str, SelectorResolver] | None = None,
        admit: AccessPolicy = planted_policy,
    ) -> EvidenceResolver:
        return EvidenceResolver(
            self.history,
            reader or self.publisher,
            planted_resolvers() if resolvers is None else resolvers,
            admit,
        )

    def primary(self) -> SourceRevision:
        return next(row for row in self.history[0].sources if row.source_id == PRIMARY_SOURCE_ID)


@dataclass
class SpyReader:
    """Records every artifact it is asked for and returns fixed bytes."""

    data: bytes
    opened: list[str] = field(default_factory=list)

    def artifact(self, revision: SourceRevision, path: str) -> bytes:
        self.opened.append(path)
        return self.data


@pytest.fixture
def store(tmp_path: Path) -> Store:
    history = publish_store(tmp_path, list)
    cases = {row.name: row for row in planted_cases(history)}
    return Store(history, LocalSnapshotPublisher(tmp_path), cases)


def test_every_planted_case_has_its_expected_outcome(store: Store) -> None:
    resolver = store.resolver()
    for case in store.cases.values():
        outcome = resolver.resolve(case.reference, allow_historical=case.historical)
        found = EVIDENCE if isinstance(outcome, EvidenceAnchor) else outcome.code
        assert found == case.expected, case.name


def test_ontology_evidence_spans_open_their_exact_passages_in_the_current_revision(
    store: Store,
) -> None:
    source, claims = planted_revised_source()
    texts = {doc.doc_id: doc.text for doc in source.docs}
    record = assemble_ontology(source, claims)
    resolver = store.resolver()
    spans = [span for concept in record.concepts for span in concept.evidence]
    assert spans
    for span in spans:
        reference = text_reference(store.primary(), f"passages/{span.doc_id}", span)
        assert reference.selector.model_dump()["locators"] == [
            row.model_dump() for row in span.locators
        ]
        outcome = resolver.resolve(reference)
        assert isinstance(outcome, EvidenceAnchor) and outcome.current
        assert outcome.evidence == TextEvidence(
            kind="text", text=texts[span.doc_id][span.char_start : span.char_end]
        )
    with pytest.raises(ValueError, match="has no artifact"):
        text_reference(store.primary(), "passages/absent.md", spans[0])


def test_an_old_anchor_is_stale_until_the_caller_opens_its_retained_revision(store: Store) -> None:
    resolver = store.resolver()
    old = store.cases["passage-superseded"].reference
    stale = resolver.resolve(old)
    assert isinstance(stale, AnchorDiagnostic) and stale.status == "stale"
    assert store.primary().revision_id in stale.detail
    retained = resolver.resolve(old, allow_historical=True)
    assert isinstance(retained, EvidenceAnchor) and not retained.current
    assert retained.evidence == TextEvidence(kind="text", text="# Pulse probe")
    current = resolver.resolve(store.cases["passage-current"].reference, allow_historical=True)
    assert isinstance(current, EvidenceAnchor) and current.current


def test_statuses_are_distinct_for_each_failure_family(store: Store) -> None:
    resolver = store.resolver()
    statuses = {
        name: outcome.status
        for name, case in store.cases.items()
        if isinstance(outcome := resolver.resolve(case.reference), AnchorDiagnostic)
    }
    assert statuses["passage-out-of-range"] == "invalid"
    assert statuses["passage-wrong-digest"] == "invalid"
    assert statuses["passage-superseded"] == "stale"
    assert statuses["passage-unknown-revision"] == "unresolved"
    assert statuses["scene-unknown-selector"] == "unresolved"
    assert statuses["record-restricted"] == "inaccessible"


def test_a_denied_reference_opens_nothing(store: Store) -> None:
    reader = SpyReader(b"")
    resolver = store.resolver(reader=reader, admit=lambda reference: False)
    outcome = resolver.resolve(store.cases["passage-current"].reference)
    assert isinstance(outcome, AnchorDiagnostic) and outcome.code == "access-denied"
    assert reader.opened == []


def test_tampered_or_substituted_bytes_are_integrity_failures(store: Store) -> None:
    reference = store.cases["passage-current"].reference
    assert isinstance(reference, EvidenceReference)
    substituted = store.resolver(reader=SpyReader(b"other bytes")).resolve(reference)
    assert isinstance(substituted, AnchorDiagnostic) and substituted.code == "artifact-integrity"

    row = next(item for item in store.primary().artifacts if item.path == PRIMARY_BODY)
    stored = store.publisher.root / "objects" / row.sha256[:2] / row.sha256
    stored.write_bytes(stored.read_bytes().replace(b"Pulse", b"Pulsar"))
    tampered = store.resolver().resolve(reference)
    assert isinstance(tampered, AnchorDiagnostic) and tampered.code == "artifact-integrity"
    with pytest.raises(SnapshotIntegrityError):
        store.publisher.artifact(store.primary(), PRIMARY_BODY)


def test_a_kind_without_a_registered_resolver_is_unresolved(store: Store) -> None:
    resolver = store.resolver(resolvers={"text": TextResolver()})
    outcome = resolver.resolve(store.cases["record-field"].reference)
    assert isinstance(outcome, AnchorDiagnostic) and outcome.code == "unknown-selector"

    class Misrouted:
        def resolve(self, target: AnchorTarget) -> TextEvidence:
            return TextResolver().resolve(target)

    misrouted = store.resolver(resolvers={"record": Misrouted()})
    outcome = misrouted.resolve(store.cases["record-field"].reference)
    assert isinstance(outcome, AnchorDiagnostic) and outcome.code == "unknown-selector"


def test_batches_are_order_independent_and_hold_only_admitted_evidence(store: Store) -> None:
    references = [case.reference for case in store.cases.values()]
    forward = store.resolver().resolve_all(references)
    backward = store.resolver().resolve_all(references[::-1] + references)
    assert anchors_bytes(forward.evidence) == anchors_bytes(backward.evidence)
    assert diagnostics_bytes(forward.diagnostics) == diagnostics_bytes(backward.diagnostics)
    assert forward.evidence.snapshot_id == store.history[0].snapshot_id
    expected = [case for case in store.cases.values() if case.expected == EVIDENCE]
    assert len(forward.evidence.anchors) == len([row for row in expected if not row.historical])
    assert all(row.reference.artifact != "restricted.json" for row in forward.evidence.anchors)
    assert b"secret" not in anchors_bytes(forward.evidence)
    assert b"secret" not in diagnostics_bytes(forward.diagnostics)


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"source_id": "planted:pulse"}, "malformed-reference"),
        ({"selector": {"kind": "text"}, "extra": object()}, "malformed-reference"),
    ],
)
def test_unreadable_payloads_are_malformed(
    store: Store, payload: dict[str, object], code: str
) -> None:
    outcome = store.resolver().resolve(payload)
    assert isinstance(outcome, AnchorDiagnostic) and outcome.code == code
    # A payload that is no reference keeps a producer-native identifier, never a key.
    assert outcome.reference_id.startswith("payload-")


def test_a_valid_payload_reads_as_the_same_reference(store: Store) -> None:
    reference = store.cases["scene-frames"].reference
    assert isinstance(reference, EvidenceReference)
    assert read_reference(reference.model_dump(mode="json")) == reference
    outcome = store.resolver().resolve(reference.model_dump(mode="json"))
    assert isinstance(outcome, EvidenceAnchor) and outcome.reference == reference


def test_a_payload_that_omits_defaults_resolves_under_its_reference_id(store: Store) -> None:
    reference = store.cases["record-whole"].reference
    assert isinstance(reference, EvidenceReference)
    payload = reference.model_dump(mode="json")
    del payload["selector"]["field"]
    outcome = store.resolver().resolve(payload)
    assert isinstance(outcome, EvidenceAnchor) and outcome.reference == reference
    assert outcome.reference_id == reference_id(reference)


def test_the_history_must_be_one_non_empty_collection(store: Store) -> None:
    other = build_snapshot("planted:other", planted_snapshot_inputs())
    with pytest.raises(ValueError, match="at least one snapshot"):
        EvidenceResolver([], store.publisher, planted_resolvers(), planted_policy)
    with pytest.raises(ValueError, match="mixes collections"):
        EvidenceResolver(
            [*store.history, other], store.publisher, planted_resolvers(), planted_policy
        )
