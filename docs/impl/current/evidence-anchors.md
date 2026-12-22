# Evidence Anchors

A reader opens a source passage, a recording interval, or a structured record field through one
typed reference bound to a [source snapshot](source-snapshots.md) revision. The producer resolves
each reference against its own snapshot history, artifacts, and audience policy. Resolution
returns evidence it may share, or a diagnostic it keeps. The
[specification](../../design/spec.md#snapshot-provenance-and-evidence-anchors) states the product
promise.

## References and selectors

`contracts.anchors.EvidenceReference` names a `source_id`, a `revision_id`, one `artifact` path
of that revision, the `artifact_sha256` the snapshot recorded for it, and one `selector`:

| Selector | Fields | Opens |
| --- | --- | --- |
| `text` | `char_start`, `char_end`, optional page and note `locators` | The exact characters of the half-open span of a UTF-8 artifact |
| `media` | `stream`, `timebase`, `start`, `end` | A half-open interval of ticks in the selector's own timebase |
| `record` | `key`, optional `field` | One record by its stable producer key, or one of its fields |

A `Timebase` is seconds per tick as an exact fraction (`numerator`, `denominator`), for example
`1/1000` for milliseconds or `1001/30000` for NTSC frames. Empty spans and intervals, a zero
timebase, and duplicate locator kinds are refused when the reference is read.
`reference_id(reference)` is the `ref` [content key](product-core.md#content-keys) of the source,
the revision key, the artifact path and digest, and the typed selector with its locators. Media
ticks and timebase enter as exact large integers, so a fraction such as `1/10000000000000000`
keys without rounding.

Text spans keep the [evidence span](product-core.md#evidence-and-contracts) rules: half-open
character offsets counted as an `EvidenceSource` document counts them, and the same optional page
and note locators. `anchors.selectors.text_reference(revision, path, span)` turns an existing
`EvidenceSpan` into a reference to the passage artifact that holds its document. A transcript
assertion keeps its exact text span as a `text` reference into the transcript. A separate `media`
reference opens the same turn in the recording.

## Resolving

`anchors.resolve.EvidenceResolver(history, reader, resolvers, admit)` resolves references against
a snapshot history, newest first, for example `LocalSnapshotPublisher.history()`. `reader` opens
artifacts; `LocalSnapshotPublisher` is one. `resolvers` maps each selector kind to a
`SelectorResolver`, and `admit` is the caller's audience policy. `resolve(reference,
allow_historical=False)` accepts a typed reference or its JSON object and returns an
`EvidenceAnchor` or an `AnchorDiagnostic`. It never raises for a bad reference. The resolver
checks in this order:

1. The policy sees only the reference. A denied reference opens nothing.
2. The source and revision must be recorded in the history. The revision must be current unless
   the caller passes `allow_historical=True`. In that case any retained revision opens, including
   a superseded or withdrawn one, and the anchor records `current: false`.
3. The artifact must belong to the revision with the reference's digest. The stored bytes must
   still match the recorded digest and size.
4. The resolver for the selector kind opens the evidence.

`resolve_all(references, allow_historical=...)` resolves each distinct reference once. It returns
an `AnchorReport` with the `EvidenceAnchors` record and the sorted diagnostics. Input order and
repeats do not change either. `anchors_bytes` and `diagnostics_bytes` give their canonical bytes.

### Diagnostics

Each code belongs to one status (`contracts.anchors.CODE_STATUS`). A diagnostic carries the
reference ID, status, code, and a detail line, never the content of the target.

| Status | Codes |
| --- | --- |
| `invalid` | `malformed-reference`, `missing-timebase`, `out-of-range`, `digest-mismatch`, `artifact-integrity`, `undecodable`, `ambiguous-key` |
| `stale` | `superseded-revision`, `withdrawn-source` |
| `unresolved` | `unknown-source`, `unknown-revision`, `unknown-artifact`, `unknown-selector`, `unknown-stream`, `stream-without-timebase`, `unknown-record`, `unknown-field` |
| `inaccessible` | `access-denied` |

`digest-mismatch` means the reference names other bytes than the revision recorded.
`artifact-integrity` means the stored bytes changed after publication. `unknown-selector` covers
a selector kind the library does not know and a kind with no registered resolver. A payload that
is no valid reference is no key input, so its diagnostic keeps a producer-native identifier:
`payload-` and the version digest of its JSON (`contracts.anchors.payload_id`).

## Selector resolvers

`anchors.selectors` provides one resolver per kind. Producers can supply their own through the
`SelectorResolver` protocol and raise `AnchorFailure(code, detail)` for their checks.

- `TextResolver()` decodes the artifact as UTF-8 and returns the span's characters.
- `MediaResolver(streams)` asks the producer's stream catalog for the artifact's streams, each a
  `MediaStream(timebase, duration)`. `convert_interval` converts the interval to the stream's own
  timebase with exact fractions. The start rounds down and the end rounds up, so the returned
  `MediaEvidence` is the seek range that covers the whole selected interval. An end beyond the
  stream's duration is `out-of-range`.
- `RecordResolver(records)` asks the producer's record catalog for a table keyed by stable key.
  `json_records(key_field)` reads a JSON array of objects, and `json_lines_records(key_field)`
  reads one object per line, splitting only at line feeds and skipping blank lines. An object
  without a non-empty string key cannot be selected, and two objects with one key make the
  artifact `ambiguous-key`. A row that is not an object or not JSON makes it `undecodable`.
  Without a field, the evidence value is the whole record.

## Evidence record

`contracts.anchors.EvidenceAnchors` is the `kn-ontology.evidence-anchors` record family, version
`2.0.0`, with its [committed schema](../../../schemas/kn-ontology.evidence-anchors/2.0.0.schema.json).
It is an opt-in `EXTENSION_FAMILIES` entry after the source snapshot. It names the collection and
the snapshot the references were resolved against. Its anchors are sorted by reference ID, and
each holds the reference, `current`, and the `text`, `media`, or `record` evidence. Validation
checks each reference ID and that the evidence kind matches the selector kind. The record holds
only admitted, resolved evidence. Diagnostics stay with the resolving producer.

## Planted fixtures and run

`kn_ontology.testing.anchors` supplies in-memory examples. `planted_media_inputs()` returns a
recorded session (`transcript.txt` and a placeholder `recording.wav`), a placeholder video
scene, and a plan with JSON records and a restricted artifact. `planted_streams` is the media
catalog: 48 kHz audio, 30 frames per second video, and one stream without a timebase.
`planted_resolvers()` and `planted_policy` refuse the restricted artifact.
`turn_references(revision, index)` returns a turn's transcript span and recording interval.

`make resolve-evidence-anchors RUN_ID=<run-id>` publishes the planted publications and these
sources under `$DATA_DIR/anchors/<run-id>/store`. It then revises the primary publication
and withdraws the secondary one. It resolves 24 planted cases (`devtools/anchor_cases.py`), each
with an expected outcome, and every ontology evidence span of the current primary source. Then it
repeats the run in `replay/`, publishing reversed inputs and resolving reversed references.
`current.json` and `retained.json` hold the shared evidence of the current and the
`allow_historical` pass, and `diagnostics.json` holds the diagnostics. `report.json` lists each
case and whether it matched, whether every span opened its exact passage, and whether the replay
bytes were identical. `passed` combines the three checks. The run fails on an output folder that
is not empty.

## Verification

`tests/anchors/test_resolve.py` covers every planted case, exact passages for ontology spans, a
stale reference and its retained revision, the four statuses, a denied reference that reads no
artifact, substituted and tampered bytes, a missing resolver, order-independent batches without
withheld content, and malformed and abbreviated payloads. `tests/anchors/test_selectors.py`
covers multibyte text, timebase conversions including NTSC, media and record failures, JSON
Lines records, and selector kinds that a resolver does not serve.
`tests/contracts/test_anchors.py` validates a resolved record against the exported schema and
refuses inconsistent records.
`tests/devtools/test_anchor_resolution.py` runs the planted resolution.
[Evidence anchor record](../records/0009-snapshot-provenance-stage-2-resolve-evidence-anchors.md).
