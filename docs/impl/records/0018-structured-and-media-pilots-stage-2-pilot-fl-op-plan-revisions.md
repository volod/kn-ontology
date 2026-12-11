# 0018 -- Pilot fl-op plan revisions

## Work contract

```markdown
#### stage-2-pilot-fl-op-plan-revisions

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Dependencies: A pinned fl-op canonical snapshot and two plan revisions for a small synthetic
  civil construction or agricultural scenario. Statements use the
  [domain profile validator](current/domain-profiles.md#validating).
- User-visible outcome: An analyst can explain which plan revision produced an assignment or
  constraint result and inspect the source record with units and valid time intact.
- Scope boundary: An offline, read-only explanation artifact. fl-op owns ODCS, solver decisions,
  and dispatch. Use an artifact exchange compatible with its Python 3.10 floor.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/fl-op/`.
- Execution path: Project a saved snapshot, plan revisions, and one planned versus observed
  example using structured anchors. Validate the artifact with the declared consumer environment.
- Acceptance gates: Resolve both revisions to the intended resource, condition, and record field.
  Check scenario isolation, typed units, and planned versus observed status. A unit mismatch or
  unknown record produces a diagnostic. Preserve the original producer artifact digests.
- Documentation target: Add a fleet artifact handoff under [current-state areas](current.md#areas).
```

## Implementation and decisions

`kn_ontology.devtools.fl_op` imports two plan and snapshot pairs using artifact schema `1.0`
from pinned [fl-op commit 1f452ec](https://github.com/volod/fl-op/tree/1f452ecaeded92c6bbbd4a86de9ded1ea7444e60).
The fixture was authored with the producer's canonical models and artifact writer. The
archive binding supplies scenario scope, file hashes, and the observation-to-task selection
for the synthetic construction work site. The projection reads saved plan decisions and checks
source pins, parent lineage, and the canonical snapshot hash. Statements and structured
anchors retain the exact producer record and field for each decision.

The first replay triggered two additional regression cases. A blank producer observation
unit now reaches profile validation as a missing unit and produces a `unit` refusal for that
measurement. An invalid assignment window now produces an input diagnostic and leaves
independent measurement and corrective evidence available. The handoff preserves the
distinct plan validity, assignment window, measurement and ingestion times.

The [fleet handoff](../current/fl-op.md) describes the JSON exchange and the CPython 3.10
consumer. The evidence concerns the offline fixture and its saved decisions.

## Acceptance evidence

Status: accepted.

- `make pilot-fl-op-plan-revisions RUN_ID=0018-fl-op-final` passed all four runtime checks.
  The same target with `RUN_ID=0018-fl-op-replay` and a separate `--archive` replay under
  `0018-fl-op-archive-replay` each reproduced all 17 files byte for byte. Run artifacts are
  under `$DATA_DIR/stage-2/<run-id>/fl-op/`.
- The native lineage is `rev-swale-1` to `rev-swale-2`, linked to `snapshot-swale-1` and
  `snapshot-swale-2` respectively. Both assignments resolve to native `asset_ids` fields.
  Excavator.A changes from available to unavailable. The recorded corrective action cites
  the lost asset and the earlier bundle. Its replacement, Excavator.B, is assigned in the
  second plan. The producer plan validity boundary is 07:45 UTC on April 8, 2026.
- The second revision retains the 18 m3 planned quantity and 17.25 m3 observed quantity,
  with `observed_at` 07:35 UTC and `ingested_at` 07:40 UTC preserved separately.
  `diagnostic-controls.json` reports `unit`, `unknown-record`, and `access-denied` for the
  respective wrong-unit, missing-record, and cross-scenario probes. Two scenarios with
  identical native rows produce disjoint ontology object IDs.
- CPython 3.10.22 ran `tests/fixtures/fl-op/verify_exchange.py` with the final run directory
  and `--report`, reopening all 43 fields against the four original artifacts. A second
  check loaded the native `Plan` and `PlanningSnapshot` models from the pinned source on
  CPython 3.10.22, round-tripped both pairs, and recomputed both native snapshot hashes.
  `consumer-evidence.json` and `producer-evidence.json` are under
  `$DATA_DIR/stage-2/0018-fl-op-final/`.
- `.venv/bin/python -m pytest tests/devtools/test_fl_op_pilot.py --tb=short` passed all
  11 focused tests. `make ci` passed all 346 tests and release compatibility.
  `make lint-md` and `git diff --check` passed.

## Handoff

`make plan-status` moved from two to one CLEAR agent task with zero human tasks. The registry
marks `structured-and-media-pilots` shipped with the ss-video and fl-op offline handoffs.
The remaining agent task is optional `stage-2-evaluate-arxiv-int-adapter`. fl-op owns
application adoption.
