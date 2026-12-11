# 0015 -- Prototype Ramble Session knowledge spaces

## Work contract

```markdown
#### stage-2-prototype-ramble-session-space

- Serves: `ramble-knowledge-spaces` -- [Ramble Session knowledge spaces](../design/spec.md#ramble-session-knowledge-spaces)
- Agent status: CLEAR
- Dependencies: The [knowledge map projections](current/knowledge-maps.md). Use synthetic
  transcript turns for the first pilot while the consumer defines its native transcript interface.
- User-visible outcome: A user can explore ideas, decisions, dissent, and unresolved questions
  across sessions and see the original speaker turns.
- Scope boundary: Reusable transcript fixture, profile, evidence and review paths, and map demo.
  Ramble Session owns recording, transcription, extraction, and long-running workflow.
- Data and artifact paths: `tests/`, `docs/`, and `$DATA_DIR/stage-2/<run-id>/ramble/`.
- Execution path: Supply two overlapping sessions, an explicit later decision, a conflicting idea,
  and a homonym. Review candidates and render topic, project, time, and status views.
- Acceptance gates: The planted questions about what changed and which evidence supports it are
  answerable from both the direct and filtered views. Resolve each citation to the correct turn.
  Retain dissent, unresolved questions, and superseded decisions. Keep label-only merges and
  uncited model suggestions out of the accepted view.
- Documentation target: Add a Ramble Session example under [current-state areas](current.md#areas).
```

## Implementation and decisions

The pilot uses two producer-authored transcript fixtures with stable turn and speaker IDs,
reviewed candidates, and maps scoped by project, time, and status. It reuses the session-notes
profile and the existing source, anchor, and map contracts. The time view replays the available
turns and decisions through the kickoff date. The latest Alpha view keeps the supersession
history. Markdown map exports display event and effective intervals alongside review decisions.

## Acceptance evidence

The first execution reached snapshot publication but failed because the scheme output directory
was missing. The fixture now creates it before writing the pinned scheme. Subsequent runs passed.

`make prototype-ramble-session-space RUN_ID=0015-ramble-final` wrote the accepted output to
`$DATA_DIR/stage-2/0015-ramble-final/ramble/`. Ten checks passed across six projection sets.
The run reopened 130 citation rows covering eight distinct admitted turns and checked exact
selector, source revision, text, and session citation. Both the full and Alpha project views
linked the superseded pulse probe choice to the accepted thermal probe decision. The early
time view showed the pulse probe while it was still accepted. Beta's choice stayed separate.

The review preserves the competing proposal and Ben's dissent. The open-status view shows
the hypothesis and unresolved heat question. The validator refused the uncited suggestion, the rejected
homonym merge kept both Ana speaker IDs, and the withheld source turn contributed no evidence.
Renaming the follow-up session updated its citations while preserving references and topic IDs.

The replay command `python -m kn_ontology.devtools.ramble_session --reverse --out <new-path>`
wrote a second run under `$DATA_DIR/stage-2/0015-ramble-replay/ramble/`. The replay regression
compares JSON and Markdown exports byte for byte. All 52 public exports matched in the recorded
replay. The focused run over Ramble and map tests passed all 22 tests.

Accepted. `make ci` passed all 323 tests and matched the release compatibility baseline.
`make coverage` passed at 94.53%, `make lint-md` passed, and `git diff --check` was clean.

## Handoff

The plan went from 5 to 4 agent tasks, all CLEAR, with 0 human tasks in both counts.
The registry marks `ramble-knowledge-spaces` shipped for the synthetic library pilot.
No open task depended on this one.
