# 0017 -- Pilot ss-video observations

## Work contract

```markdown
#### stage-2-pilot-ss-video-observations

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Dependencies: A pinned, offline ss-video artifact format and a synthetic or openly reusable
  benign scene fixture. Cross-service publication would require the consumer's ss-common contract.
  Statements use the [domain profile validator](current/domain-profiles.md#validating).
- User-visible outcome: An analyst can trace a verified timeline statement to its video interval.
- Scope boundary: A read-only semantic projection over archived observations. The existing
  ss-video verifier, track identity, event scheduling, and service contracts remain authoritative.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/ss-video/`.
- Execution path: Adapt a small verified scene relation plus an unresolved model proposal under
  a pinned timeline schema. Reference their intervals by source revision and stream timebase.
- Acceptance gates: Exact seek range and scoped track ID survive serialization and replay.
  Unverified proposals stay out of the verified view. Missing timebase, wrong stream or revision,
  and out-of-range intervals have distinct diagnostics. The source artifact digest stays intact.
- Documentation target: Add a media handoff under [current-state areas](current.md#areas).
```

## Implementation and decisions

`kn_ontology.devtools.ss_video` projects archived entered-region events and bounded unresolved
pickup proposals through the existing snapshot, anchor, and statement APIs. The inputs follow
`ss-video.scene-timeline.v1` and related analysis4d artifact versions from
[ss-video commit 703e3c9](https://github.com/volod/ss-video/tree/703e3c943dbc960a16cbc859680172c5a7ba5255).
The pinned verifier ran over synthetic tabletop geometry with the unavailable semantic
reviewer. The binding links its native manifest to the H.264 fixture and supplies the clip's
zero-origin stream clock. The repository fixture is ASCII-encoded. Replay preserves and
exposes the decoded media file and all original producer bytes.

The first replay resolved the planted event. A reversed multi-event regression exposed that
statement digest order could place timeline entries out of time order. The verified export now
orders by seek start, seek end, and producer event ID. The same test checks outward rounding for
sub-tick bounds. A revision control verifies that an older archive cannot be joined to a newer
manifest even when the media bytes and source ID agree.

See the [ss-video handoff](../current/ss-video.md) for input records, supported claims, and
the archive replay command.

## Acceptance evidence

Status: accepted.

- `make pilot-ss-video-observations RUN_ID=0017-ss-video-final` passed all six replay checks.
  The same target with `RUN_ID=0017-ss-video-replay` reproduced all 29 output files byte for
  byte. Replaying the final raw `archive/` with `--archive` into
  `$DATA_DIR/stage-2/0017-ss-video-raw-replay/ss-video/` reproduced 28 files. Its report omits
  the fixture-only disposition check.
- The accepted `evt-tile-enters` statement still names `Track.07` after serialization and
  replay. The half-open seek range is `[30030, 60060)` on stream `0` at `1/30000` seconds per
  tick. FFprobe matched the stream, starting PTS and duration. FFmpeg decoded 30 selected
  frames from PTS 30030 through 59059 and found the tile at the tray center in each frame.
  The results are in `decoder-evidence.json` under `$DATA_DIR/stage-2/0017-ss-video-final/`.
- The pinned checkout's `validate_bundle`, `recheck_events`, and `verify_proposals` reproduced
  `accepted` for the entry and `uncertain` for `audit-proposal-lift`. Its statement is review
  data with state `proposed`. The verified export has one event. See
  `producer-verifier-evidence.json` in the same run directory.
- `diagnostic-controls.json` distinguishes `missing-timebase`, `unknown-stream`,
  `unknown-revision`, and `out-of-range`. The focused tests also exercise an untimed stream,
  a stale archive against a newer snapshot, a tampered producer record, and a failed proposal
  interval alongside a valid event. They cover the verified and audit export boundaries.
- The producer manifest and stored bytes agree. The playable clip's SHA-256 is
  `dc938ada5252ffc7f79ff0d19996f09e3507a26d773f8380cffabc0615a2995b` in the binding, archive,
  and snapshot. Runtime artifacts are under `$DATA_DIR/stage-2/<run-id>/ss-video/`.

- `.venv/bin/python -m pytest tests/devtools/test_ss_video_pilot.py --tb=short` passed all eight
  focused tests. `make ci` passed all 335 tests and release compatibility. `make lint-md`
  and `git diff --check` passed.

## Handoff

`make plan-status` moved from three to two CLEAR agent tasks with zero human tasks. The registry
links the ss-video pilot and keeps `structured-and-media-pilots` planned while the required
`stage-2-pilot-fl-op-plan-revisions` task remains open. ss-video owns workflow adoption and
ss-common owns cross-service publication.
