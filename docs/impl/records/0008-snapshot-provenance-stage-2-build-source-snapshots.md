# 0008 -- stage-2-build-source-snapshots

## Work contract

```markdown
#### stage-2-build-source-snapshots

- Serves: `snapshot-provenance` -- [Snapshot provenance and evidence anchors](../design/spec.md#snapshot-provenance-and-evidence-anchors)
- Agent status: CLEAR
- Dependencies: The [release compatibility gate](current/product-core.md#release-compatibility)
  and the [source citation](current/product-core.md#source-citations) the views carry.
- User-visible outcome: A producer can replay and compare immutable snapshots and open the
  evidence associated with each source revision.
- Scope boundary: Typed snapshot, manifest, and delta behavior with a local reference publisher.
  Leave persistence backends, source acquisition, and licensing policy to producers.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/snapshots/`.
- Execution path: Reuse the catalog and content-digest machinery. Build a pinned manifest and
  deterministic delta over planted publications. Exercise a complete and a partial update.
- Acceptance gates: Replay and reordered inputs reproduce manifest bytes. One edit creates one
  source revision and leaves the old artifact readable. A changed source citation alone is a
  metadata update and creates no revision. Explicit withdrawal and incomplete refresh
  behave differently. Test invalid digests, duplicate source keys, failure before publication,
  and retry. The new manifest is an opt-in `EXTENSION_FAMILIES` entry, and
  `make check-compatibility` passes alongside `make check-contracts`.
- Documentation target: Add a snapshot reference under [current-state areas](current.md#areas).
```

## Implementation and decisions

- Contract. `contracts/snapshot.py` defines `SourceSnapshot`, the `kn-ontology.source-snapshot`
  `1.0.0` family. It is the first `EXTENSION_FAMILIES` entry, and `make generate-contracts`
  committed its schema. `FAMILIES`, the default `schema_exports()` selection, and the five released
  schema bytes are unchanged. The model computes every identity from content and checks it on
  every read. `content_sha256` covers the sorted artifact paths, digests, and sizes.
  `revision_id` covers the logical source ID and that content. `snapshot_id` covers every other
  manifest field. Validation also checks that `changes` describe the view, its carried sources,
  and its retirements.
- Digest machinery. Artifact digests are SHA-256, as for scheme files and source identity, with
  the existing `SHA256_PATTERN`. Identity digests use compact, key-sorted ASCII JSON. Manifest
  bytes use `catalog.json_bytes`, the canonical form of the schema exports. The citation is
  checked by `port.source_citation`.
- Decision: the citation is stored beside the revision and enters no digest. A changed citation
  alone is therefore a `metadata` change with the same `revision_id` and `content_sha256`, as the
  [source citation](../current/product-core.md#source-citations) contract requires.
- Decision: completeness is declared per build. A partial build carries every base source it did
  not receive and marks it `refreshed: false` with an `unrefreshed` change. A complete build
  retires such a source as `retired`. An explicit withdrawal is `withdrawn` in either mode.
  Retired sources keep their last revision in `retired`, so their artifacts stay readable from the
  current snapshot. A returning source is `added` again.
- Decision: `compare_snapshots(old, new)` works for any two snapshots of one collection and takes
  the removal reason from `new.retired`. For consecutive snapshots it equals the recorded
  `changes`, so the stored delta and the computed one share one rule (`build._changes`).
- Decision: build provenance is recorded per snapshot, as the specification states. Each entry is
  an extractor, profile, review record, scheme, or other input, pinned by a version or digest.
  Per-source provenance was not needed for any planted case.
- Publisher. `snapshot/publish.py` stores artifacts once by digest, then the manifest, and moves
  `CURRENT` last, each by an atomic rename. Refused input is detected while building, before any
  write. Reads verify artifact digest and size and reject a manifest whose file name and ID
  differ. The publisher assumes one writer per folder. Locking and other backends stay with
  producers, as the scope boundary states.
- Fixture and run. `testing.planted_revised_source()` adds one sentence to the primary planted
  source. `testing/snapshots.py` turns both planted publications into inputs: their passages and
  assembled ontology records. `devtools/snapshot_replay.py`, run by `make
  replay-source-snapshots`, publishes six steps that cover every change kind. It then replays
  them with reversed sources and artifacts.
- Complexity gate: `build_snapshot` and the change validator were split
  (`_next_view`, `_check_in_view`) to stay within the cognitive-complexity limit of 15.

## Acceptance evidence

Status: accepted.

- Replay and reordering: `test_replay_and_reordered_inputs_reproduce_the_manifest_bytes`
  reverses sources, artifacts, and provenance and compares bytes. In
  `$DATA_DIR/stage-2/20261211-snapshots-final/snapshots/report.json`, `replay_identical` is
  true for all six steps. The snapshot IDs equal those of the earlier
  `20261211-snapshots-dev` run, so a separate process reproduces the same manifests.
- One edit, one revision, old artifact readable:
  `test_one_edit_creates_one_revision_and_records_the_previous_one` produces exactly one
  `revised` row. `test_an_edit_publishes_a_new_revision_and_the_old_artifact_stays_readable`
  reads the old and new body passages and the old ontology record after the edit. The replay
  report records `first_revision_body_readable: true` after six steps.
- Citation only: `test_a_changed_citation_alone_is_a_metadata_update_with_no_revision` keeps
  every revision and content digest. Rebuilding with the same citation records no change.
- Withdrawal and incomplete refresh: `test_withdrawal_partial_refresh_and_complete_absence_differ`
  shows `unrefreshed` (the source stays in view), `withdrawn`, and `retired`, each with its
  own snapshot ID. Retired sources keep their last revision.
- Invalid digests: a malformed declared digest and one that differs from the bytes are refused.
  Altered and missing artifacts, an altered manifest, and a manifest stored under another ID
  raise `SnapshotIntegrityError`.
- Duplicate source keys: refused by `build_snapshot`, and the publisher writes nothing.
  Duplicate artifact paths and provenance entries are refused too.
- Failure before publication and retry: with the `CURRENT` write failing, the previous
  snapshot stays current, its artifacts are readable, and no temporary file remains. The retry
  publishes manifest bytes equal to a clean store's.
- Contracts and compatibility: `make check-contracts` passed. `make check-compatibility` reported
  `Matches the release-v1.0.0.json release baseline.` `make check-compatibility-clean-env`
  matched from a clean Python 3.12.3 wheel install
  (`$DATA_DIR/stage-2/20261211-snapshots-final/compatibility/`). The exported schema validates a
  published manifest.
- `make ci` passed with 193 tests (155 before). `make quality` passed with 93% branch coverage
  overall and 99% for the new contract and builder. Markdown lint and the source and wheel build
  also passed. The wheel includes the new schema.

## Handoff

- Plan: 12 tasks (12 agent, zero human) before; 11 tasks (11 agent, zero human) after.
- `snapshot-provenance` stays `planned`: `stage-2-resolve-evidence-anchors` still serves it. That
  task no longer requires this one, and its dependencies link the
  [source snapshot reference](../current/source-snapshots.md). Its references can name a
  `revision_id` and open artifacts through `LocalSnapshotPublisher.artifact`.
- Producers own adoption: book-ocr and later producers choose logical source IDs, persist
  manifests in their own storage or with the reference publisher, and serialize writers.
