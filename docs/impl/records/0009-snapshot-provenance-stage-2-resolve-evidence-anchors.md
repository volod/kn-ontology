# 0009 -- stage-2-resolve-evidence-anchors

## Work contract

```markdown
#### stage-2-resolve-evidence-anchors

- Serves: `snapshot-provenance` -- [Snapshot provenance and evidence anchors](../design/spec.md#snapshot-provenance-and-evidence-anchors)
- Agent status: CLEAR
- Dependencies: The [source snapshot](current/source-snapshots.md) revisions and artifact
  digests that a reference names, and the publisher that opens their artifacts.
- User-visible outcome: A reader can open a source passage, recording interval, or structured field
  through one typed evidence interface bound to the correct revision.
- Scope boundary: Selector and resolver protocols for text, media time, and structured record keys.
  Consumers resolve and authorize their own artifacts. Existing text span semantics carry forward.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/anchors/`.
- Execution path: Reuse `EvidenceSource` for text. Define an additive selector contract and use
  in-memory adapters for transcript, frame-time, and record examples.
- Acceptance gates: Check exact passage, timebase conversion and interval, and structured key/field
  resolution. Test invalid ranges, stale versions, wrong digests, unknown selectors, inaccessible
  targets, and a retained historical reference. Failures produce diagnostics instead of evidence.
- Documentation target: Add selector and resolver docs under [current-state areas](current.md#areas).
```

## Implementation and decisions

- Contract. `contracts/anchors.py` defines `EvidenceReference` with `text`, `media`, and `record`
  selectors, the resolved `TextEvidence`, `MediaEvidence`, and `RecordEvidence`, the
  `AnchorDiagnostic` row, and the `EvidenceAnchors` record, the `kn-ontology.evidence-anchors`
  `1.0.0` family. It is the second `EXTENSION_FAMILIES` entry, and `make generate-contracts`
  committed its schema. `FAMILIES`, the default exports, and the released schema bytes are
  unchanged. References reuse the snapshot patterns for logical IDs, revision IDs, artifact paths,
  and digests. Text selectors reuse the evidence locators.
- Decision: one selector per reference. A transcript assertion is a `text` reference into the
  transcript, so its exact span survives. A separate `media` reference opens the recording. This
  keeps each reference bound to one artifact digest.
- Decision: a timebase is an exact fraction of seconds per tick, and conversion uses `Fraction`.
  The start rounds down and the end rounds up, so the seek range covers the selected interval and
  is never empty. Media evidence reports the stream's own ticks, so no float enters a record.
- Decision: four statuses (`invalid`, `stale`, `unresolved`, `inaccessible`) with a fixed code for
  each failure (`CODE_STATUS`). A reference to a stored artifact whose bytes no longer match is
  `artifact-integrity`, distinct from a reference that names other bytes (`digest-mismatch`).
  An unknown selector kind and a kind with no registered resolver are both `unknown-selector`.
- Decision: the access policy runs first and sees only the reference, so a denied target is
  never located or read. Diagnostics never carry target content, and the shared record holds only
  resolved evidence.
- Decision: references resolve against the current snapshot by default. A superseded or withdrawn
  revision is `stale` until the caller passes `allow_historical=True`. Then any revision recorded
  in the history opens, with `current: false`. A known source with an unrecorded revision is
  `unknown-revision`.
- Resolution (`anchors/resolve.py`) also checks the bytes it reads against the recorded digest
  and size, so a producer's own reader without verification cannot substitute content.
  `anchors/selectors.py` holds the text, media, and record resolvers, `convert_interval`,
  `json_records`, and `text_reference`, which turns an existing `EvidenceSpan` into a reference.
  Producers keep stream and record catalogs and authorization, as the scope boundary states.
- Fixtures and run. `testing/anchors.py` holds the in-memory transcript, frame-time, and record
  examples. `devtools/anchor_cases.py` plants 24 cases with expected outcomes, and
  `devtools/anchor_resolution.py`, run by `make resolve-evidence-anchors`, resolves them and every
  ontology span of the current primary source, then replays the run from reversed inputs.
- Fix during review: a JSON payload that omitted a defaulted field, such as a record selector's
  `field`, got its ID from the raw payload. Building the anchor then failed its ID check. A parsed
  reference now always uses `reference_id` of the typed reference, and
  `test_a_payload_that_omits_defaults_resolves_under_its_reference_id` covers it.
- Test upkeep: the snapshot family test and the schema drift test counted one extension family.
  They now follow `EXTENSION_FAMILIES` and `published_families()`.

## Acceptance evidence

Status: accepted.

- Exact passage: in `$DATA_DIR/stage-2/20261211-anchors-final/anchors/report.json`, all 11
  ontology evidence spans of the revised primary source open their exact characters
  (`ontology_spans_exact: true`). `test_ontology_evidence_spans_open_their_exact_passages_in_the_current_revision`
  compares each one with `EvidenceSource` document text and checks that locators carry forward.
  `test_text_spans_count_characters_as_evidence_source_documents_do` covers multibyte text.
- Timebase conversion and interval: `scene-frames` opens frames `[75, 121)` at 1/30 s for
  `[2510, 4010)` ms. `transcript-turn-recording` opens samples `[201600, 470400)` at 1/48000 s.
  `test_intervals_convert_to_the_covering_ticks_of_another_timebase` covers milliseconds,
  frames, samples, and NTSC `1001/30000` in both directions and checks coverage.
- Structured key and field: `record-field` returns `hours: 2.5` for `task-2`, and `record-whole`
  returns the full record. Unknown key and field, a duplicate key, and non-JSON input produce
  distinct diagnostics.
- Invalid ranges: `passage-out-of-range`, `scene-out-of-range`, and an empty span
  (`malformed-reference`). Empty selectors and a zero timebase are refused by the contract.
- Stale versions: `passage-superseded` and `passage-withdrawn` are `stale`. A fabricated revision
  is `unknown-revision`.
- Wrong digests: `passage-wrong-digest` is `digest-mismatch`. Tampered store bytes and a reader
  that returns other bytes are `artifact-integrity`.
- Unknown selectors: a `region` selector and a kind with no resolver are `unknown-selector`. A
  media selector without a timebase is `missing-timebase`, and an untimed stream is
  `stream-without-timebase`.
- Inaccessible targets: `record-restricted` is `access-denied`. `test_a_denied_reference_opens_nothing`
  shows that no artifact is read. The restricted record's content appears in neither the evidence
  nor the diagnostics.
- Retained historical reference: with `allow_historical`, the pre-edit `# Pulse probe` passage
  and the withdrawn source's passage both open with `current: false` (`retained.json`).
- Failures produce diagnostics: the run reports `all_cases_match: true` for 24 cases, which
  produce 8 evidence outcomes and 16 diagnostics covering all four statuses. `current.json` holds
  17 anchors: 6 cases and 11 spans. `replay_identical: true` holds for the evidence and diagnostic
  bytes from reversed inputs.
- `make ci` passed with 234 tests (193 before). `make quality` passed with 94% branch coverage
  overall, Markdown lint, and the source and wheel build. The wheel includes the new schema.
  `make check-compatibility` and `make check-compatibility-clean-env` (Python 3.12.3) reported
  `Matches the release-v1.0.0.json release baseline.`

## Handoff

- Plan: 11 tasks (11 agent, zero human) before; 10 tasks (10 agent, zero human) after.
- `snapshot-provenance` is now `shipped` and links the source snapshot and evidence anchor pages.
- `stage-2-define-profiles-and-statements` and `stage-2-index-source-passages` no longer require
  this task. Their dependencies link the [evidence anchor reference](../current/evidence-anchors.md).
  Statements and passage hits can cite `EvidenceReference` objects.
- Producers own adoption. ss-video and fl-op supply stream and record catalogs and their audience
  policy. They can exchange references and evidence through the committed schema without
  importing the library.
