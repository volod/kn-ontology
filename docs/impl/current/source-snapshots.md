# Source Snapshots

A producer records each build of its source collection as an immutable snapshot. A snapshot
names every source revision and artifact digest, the citation recorded with each revision, the
extractors, profiles, and review records that affected the build, and how the build differs from
the one before it. Replaying the same input reproduces the same manifest bytes. The
[specification](../../design/spec.md#snapshot-provenance-and-evidence-anchors) states the
product promise. [Evidence anchors](evidence-anchors.md) open a passage, interval, or record
inside a recorded revision.

## Manifest

`contracts.snapshot.SourceSnapshot` is the `kn-ontology.source-snapshot` record family, version
`2.0.0`, with its [committed schema](../../../schemas/kn-ontology.source-snapshot/2.0.0.schema.json).
It is the first entry in `EXTENSION_FAMILIES`. The default `schema_exports()` selection and the
five released families are unchanged. A consumer opts in with
`schema_exports(FAMILIES + EXTENSION_FAMILIES)`.

- A **logical ID** names a collection or a source as a producer namespace, a colon, and a
  lowercase key, for example `book-ocr:pulse`.
- A **source revision** lists its artifacts by relative path, sorted, with each SHA-256 digest
  and size. `content_sha256` is the version digest of that list. `revision_id` is the `rev`
  [content key](product-core.md#content-keys) of the source ID and that digest. An edit to any
  artifact creates one new revision. Two sources with equal content have equal content digests
  but distinct revisions.
- The **citation** is recorded beside the revision and follows the
  [source citation](product-core.md#source-citations) rule. It enters no digest or key, so a
  changed citation alone keeps the revision.
- `sources` is the snapshot's view. `refreshed` is false for a source that a partial build
  carried forward without new input.
- `retired` keeps the last revision of each source that left the view, with the reason
  `withdrawn` or `retired`. Its artifacts stay readable from the current snapshot.
- `provenance` lists entries of kind `extractor`, `profile`, `review`, `scheme`, or `other`,
  each pinned by a version, a digest, or both.
- `base` names the previous snapshot. `changes` lists how each source differs from it.
- `snapshot_id` is the `snap` key of the collection, the base snapshot as its declared
  predecessor, and the version digest of every other field.

Each version digest is SHA-256 over compact, key-sorted ASCII JSON (`keys.version_digest`). A
manifest is stored as `manifests/<snapshot key>.json`.
The manifest's bytes use the catalog's canonical form (`snapshot.build.snapshot_bytes`). Reading a
manifest recomputes every artifact list, revision, and snapshot ID. It also checks that the
changes describe the view. A manifest edited after publication is refused.

## Building and comparing

`snapshot.build.build_snapshot(collection, sources, base=..., completeness=..., withdrawn=...,
provenance=...)` returns the next snapshot. Each `SourceInput` carries a source ID, its
`SourceArtifact` bytes, and an optional citation. A producer can declare an artifact's SHA-256;
a malformed digest or one that differs from the bytes is refused. Input order does not matter.

| Change | When |
| --- | --- |
| `added` | The source is not in the base view. This includes a retired source that returns. |
| `revised` | The source has a new revision. |
| `metadata` | Same revision, different citation. |
| `unrefreshed` | A partial build received no input for the source and carried it forward. |
| `withdrawn` | The producer withdrew the source explicitly, in a partial or a complete build. |
| `retired` | A complete build received no input for a source in the base view. |

An unchanged source has no row. Only an explicit withdrawal or a complete build removes a source
from the view. `compare_snapshots(old, new)` reports the same kinds between any two snapshots of
one collection. For a snapshot and its base, it equals the recorded `changes`.

The builder refuses, as `SnapshotError`, a duplicate source key, a duplicate artifact path, a
duplicate provenance entry, an invalid logical ID, path, or citation, a source with no artifacts,
the withdrawal of a source not in the base view or of one also refreshed, and a base from another
collection.

## Local reference publisher

`snapshot.publish.LocalSnapshotPublisher(root)` keeps one collection's snapshots in a folder:

```text
<root>/objects/<first two hex>/<sha256>   artifact bytes, stored once by digest
<root>/manifests/<snapshot-id>.json       every published manifest
<root>/CURRENT                            the current snapshot ID
```

`publish` builds on the current snapshot. It stores new artifacts, then the manifest, and moves
`CURRENT` last. Each write renames a finished temporary file over its target. Refused input
writes nothing. A failure before `CURRENT` moves leaves the previous snapshot current and
readable, and a retry publishes the same manifest bytes. `current`, `snapshot(id)`, and
`history()` (newest first, following `base`) read manifests. `artifact(revision, path)` returns
one artifact of any recorded revision, including a retired one. A missing or altered artifact or
manifest raises `SnapshotIntegrityError`. The publisher assumes one writer per folder. Producers
that keep their own storage can call `build_snapshot` and persist the manifest bytes themselves.

## Planted fixture and replay run

`kn_ontology.testing.snapshots.planted_snapshot_inputs(revised=..., citations=...)` supplies the
two planted publications as inputs. It includes each passage as UTF-8 Markdown under
`passages/` and the assembled `ontology/ontology.json` record. `revised=True` uses
`testing.planted_revised_source()`, the primary source with one sentence appended.

`make replay-source-snapshots RUN_ID=<run-id>` publishes six steps under
`$DATA_DIR/snapshots/<run-id>/store`. The steps are a complete initial build, a partial
edit, a citation-only change, a complete build without one source, its return, and an explicit
withdrawal. The run then publishes the same steps into `replay/` with sources and artifacts in
reverse order. `report.json` lists each step's changes and records whether the two stores hold
identical manifest bytes. It also records whether the first revision's passage is still
readable, and `passed` combines both checks. The run fails on an output folder that is not
empty.

## Verification

`tests/snapshot/test_build.py` covers replay and reordering, one edit, a citation-only change,
withdrawal compared with partial and complete builds, a returning source, distant comparisons,
digest checks, and refused input. `tests/snapshot/test_publish.py` covers history, an old
artifact after an edit, a failure before `CURRENT` moves, a retry, refused input, and altered or
missing artifacts and manifests. `tests/contracts/test_snapshot.py` validates a published
manifest against the exported schema and checks that the family is opt-in. It also refuses
inconsistent manifests and changes. `tests/devtools/test_snapshot_replay.py` runs the replay.
[Source snapshot record](../records/0008-snapshot-provenance-stage-2-build-source-snapshots.md).
