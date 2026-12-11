# Ramble Session pilot

Run `make prototype-ramble-session-space RUN_ID=<run-id>` with a new or empty output directory.
The pilot writes JSON and Markdown maps under `$DATA_DIR/stage-2/<run-id>/ramble/`. It uses
producer-supplied turns and review decisions from two synthetic sessions. Ramble Session owns
the native transcript format, recording, transcription, extraction, and operator workflow.

## Explore the output

| Directory or file | What to look for |
| --- | --- |
| `topic/` | Full audience projection. The topic map shows the accepted thermal probe. The review map links the superseded pulse probe choice to its replacement. |
| `project-alpha/` | The same change, original citations, and dissent in the Alpha project. |
| `project-beta/` | Beta's separate decision to use a pulse probe on the bench. |
| `time-first/` | Alpha through the kickoff on March 1, 2026. The accepted choice was the pulse probe at that point. |
| `status-open/` | The vented housing idea, the power-savings hypothesis, and the unresolved question about escaping heat. |
| `renamed/` | Updated follow-up session citations with the same statement and concept links. |
| `answers.json` | Map edge IDs, review state, replacement link, and the exact speaker turns for the planted questions. |
| `turns.json` | All eight admitted turns indexed by reference ID, including session, speaker ID, ordinal, optional timestamps, and the exact text. |

In each directory, open `review.md` to follow the decision history or `source.md` to read the
admitted transcript excerpts. The Alpha review retains Ben's documented dissent and a competing
proposal to keep the pulse probe. The two speakers named Ana have different IDs. The rejected
homonym merge stays visible in the full review. The vented housing idea keeps one node ID and
cites both sessions. Each citation resolves to a half-open text span in `transcript.txt`.

## Reuse the pilot

`testing.ramble_transcripts.build_transcripts` publishes the turns with stable keys and source
citations, then builds their audience-scoped passage catalog. The artifact retains the original
speaker text. Optional millisecond offsets describe the position within the session. The exact
text reference is the evidence link. The run's `store/` holds the full synthetic source input,
including a withheld turn, while the maps and turn index contain the admitted excerpts.

`testing.ramble_review.ramble_profile` extends the planted session-notes profile with
hypotheses and questions. The pilot builds typed statements and review records, then calls
[map projection](knowledge-maps.md) using project and status facets. The time view admits the
turns available by the chosen day and replays the producer's decisions through that day. It
keeps event time, effective time, and review time distinct. The follow-up date uses the
Alpha project view with the latest review history.

The validator refuses the uncited model suggestion before projection. The withheld turn
and its dependent claim remain outside the maps. Session renaming changes the snapshot
citation and keeps the original text revision, exact selectors, and topic links.

The [task record](../records/0015-ramble-knowledge-spaces-stage-2-prototype-ramble-session-space.md)
holds the acceptance and replay evidence.
