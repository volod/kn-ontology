# fl-op plan revision pilot

Run `make pilot-fl-op-plan-revisions RUN_ID=<run-id>` with a new or empty output directory.
The run writes to `$DATA_DIR/stage-2/<run-id>/fl-op/`. The synthetic construction fixture
uses two immutable plan revisions and their canonical snapshots, authored with the pinned
[fl-op canonical models](https://github.com/volod/fl-op/tree/1f452ecaeded92c6bbbd4a86de9ded1ea7444e60/src/fl_op/canonical).

| Plan revision | Plan validity (April 8, 2026 UTC) | Excavator assignment | Archived condition |
| --- | --- | --- | --- |
| `rev-swale-1` | 06:00 to 07:45 | Excavator.A, planned for 07:00 to 09:30 | Excavator.A available. |
| `rev-swale-2` | 07:45 to 12:00 | Excavator.B, planned for 08:00 to 10:00 | Excavator.A unavailable from 07:45. The saved corrective action identifies it as the lost asset. |

The second revision retains the 18 m3 planned excavation quantity and includes a separate
17.25 m3 observed volume at 07:35. The source recorded the observation at 07:40. The
projection preserves the measurement instant, ingestion time, and planned assignment window.

## Inspect the handoff

| Artifact | Contents |
| --- | --- |
| `explanation.json` | Versioned exchange with scenario, plan lineage, native snapshot ID and hash, plan validity, and typed statements. Each statement cites its resolved native record fields. |
| `profile.json` | The domain profile for resources, conditions, corrective actions, and earthwork volume. |
| `diagnostics.json` and `diagnostic-controls.json` | Revision-scoped refusals and controls for an unknown record, a mismatched unit, and cross-scenario access. |
| `archive/` and `store/` | Original producer bytes, the archive binding, and content-addressed snapshot history. |
| `report.json` | Producer pin and replay checks. |

The explanation uses the [domain profile validator](domain-profiles.md#validating) for values
and qualifiers. Every structured anchor names a source revision, artifact digest, native record
key, and field. For example, `assignment/assignment-cut-swale` opens `asset_ids` in the selected
plan revision and `asset/Excavator.A` opens `status` in the matching snapshot. The same native
IDs can occur in multiple scenarios. Each scenario gets its own source and object identities,
and the resolver admits only that scenario's source.

## Replay another saved archive

Use `.venv/bin/python -m kn_ontology.devtools.fl_op.run --archive <dir> --out <dir>`. The input
directory contains an [archive binding](../../../tests/fixtures/fl-op/archive.json) with the
producer commit, scenario and task IDs, and paths and SHA-256 digests for each native
`plan.json` and `snapshot.json` pair. Keep the pairs in parent revision order. An optional
`observation_id` selects an earthwork volume measurement for the task's work site in that
snapshot.

The reader uses native artifact schema `1.0`, verifies both the file digests and canonical
snapshot hashes, and requires each plan to cite its paired snapshot. The supported projection
covers assigned asset and operator fields, native resource statuses, the recorded asset-loss
action, and planned and observed volume in `m3`. An invalid assignment window or measurement
affects the corresponding explanation rows. The archive remains readable after a row refusal.

Use the standard-library consumer under Python 3.10 to reopen the cited fields:

```bash
python3.10 tests/fixtures/fl-op/verify_exchange.py <run-dir> --report <report.json>
```

The pilot verified 43 cited fields on CPython 3.10.22 and independently round-tripped the four
source files through fl-op's native models on the same interpreter. fl-op owns ODCS, solver
decisions, dispatch, and any application adoption. See the
[acceptance record](../records/0018-structured-and-media-pilots-stage-2-pilot-fl-op-plan-revisions.md).
