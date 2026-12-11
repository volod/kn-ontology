# ss-video observation pilot

Run `make pilot-ss-video-observations RUN_ID=<run-id>` with a new or empty output directory.
The pilot writes to `$DATA_DIR/stage-2/<run-id>/ss-video/`. It uses a three-second synthetic
clip of a tile entering a tray and a post-verifier archive built from the pinned
[ss-video analysis4d schemas](https://github.com/volod/ss-video/blob/703e3c943dbc960a16cbc859680172c5a7ba5255/src/selfsuvis/pipeline/analysis4d/schemas.py).

| Artifact | Contents |
| --- | --- |
| `verified.json` | The verified entry event with scoped track ID, exact seek range, and reference to the original timeline row. Rows sort by seek range and producer event ID. |
| `statements.json` and `profile.json` | The pinned domain profile and its reviewed statements. The unresolved pickup proposal is `proposed`. The verified view contains the entry event. |
| `anchors.json` | Resolved media interval and native record for each admitted statement. |
| `anchor-diagnostics.json` and `diagnostic-controls.json` | Input evidence failures and the planted diagnostic cases. |
| `archive/` and `store/` | The original clip, producer files and binding, and their content-addressed snapshot. |
| `report.json` | Snapshot and revision, source digests, and replay checks. |

The verified event opens stream `0` over ticks `[30030, 60060)` at `1/30000` seconds per
tick, corresponding to `[1.001, 2.002)` seconds. The decoded range covers 30 frames. The
producer track ID is `Track.07`. The scoped ontology ID includes the source ID, revision,
mission, stream, and exact raw track ID. The pinned native verifier reproduced both the event
acceptance and the unresolved proposal. See the
[acceptance record](../records/0017-structured-and-media-pilots-stage-2-pilot-ss-video-observations.md).

## Replay a producer archive

Use `.venv/bin/python -m kn_ontology.devtools.ss_video.run --archive <dir> --out <dir>` to
replay the raw `archive/` from a run or a local archive using the same producer format. The
directory contains the native `manifest.json`, the files listed in it, a raw `clip.mp4`, and a
producer-supplied `media-binding.json`. Follow the
[fixture binding](../../../tests/fixtures/ss-video/media-binding.json) for the required fields.
The binding pins the producer commit, mission, manifest and clip digests, source ID, stream ID,
timebase and duration. This pilot supports a single zero-origin clip on the same clock origin
as the timeline. The caller supplies stream metadata for that clip. The replay checks the bytes
against both the binding and native manifest.

The pilot reads `ss-video.scene-timeline.v1` together with the track, graph-delta, proposal, and
manifest artifacts. It projects accepted `entered_region` events with a bound track, region,
and archived track evidence. The supported unresolved action is a `picked_up` proposal with
a declared interval and track. Graph nodes can name a native track through their `track_id`.
The adapter preserves original producer bytes and ignores event and proposal rows superseded
by another row in the archive. An empty verified view is valid.

The [domain profile validator](domain-profiles.md#validating) checks typed endpoints and
mission, coordinate-frame, and stream qualifiers. The [evidence resolver](evidence-anchors.md)
opens both the native record and the video span against the archived revision. Decimal timeline
seconds convert exactly to rational ticks, with outward rounding for sub-tick bounds. Missing
selector timebase, absent stream, unknown revision, and interval beyond stream end report
`missing-timebase`, `unknown-stream`, `unknown-revision`, and `out-of-range` respectively.
A stream catalog without a clock reports `stream-without-timebase`.

ss-video owns scene inference, verifier decisions, track identity, and scheduling. This handoff
is a read-only offline exchange. Cross-service publication is governed by ss-common.
