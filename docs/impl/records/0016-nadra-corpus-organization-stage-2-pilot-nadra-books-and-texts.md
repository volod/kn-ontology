# 0016 -- Pilot Nadra books and texts

## Work contract

```markdown
#### stage-2-pilot-nadra-books-and-texts

- Serves: `nadra-corpus-organization` -- [Nadra corpus organization](../design/spec.md#nadra-corpus-organization)
- Agent status: CLEAR
- Dependencies: The [scoped coverage evaluator](current/coverage-profiles.md). Two synthetic or
  openly reusable book publications and a short text with planted coverage changes and curator
  labels, prepared as part of the task.
- User-visible outcome: A curator can search a mixed corpus, navigate complementary knowledge
  maps, and triage why a concept or relationship needs follow-up.
- Scope boundary: An end-to-end library fixture and documented Nadra handoff. Nadra owns indexing
  jobs, corpus and review storage, access policy, and the user-facing workflow.
- Data and artifact paths: `tests/`, `docs/`, and `$DATA_DIR/stage-2/<run-id>/nadra/`.
- Execution path: Pin a small vocabulary and question list. Build the passage index and all map
  views, label the test corpus, and compare map-assisted question answering and gap triage with
  lexical search using the same questions and evidence budget. Measure indexing elapsed time and
  peak memory on a declared corpus size for a full build and a one-source update.
- Acceptance gates: Exact source citations, at least one verified cross-source path, and one
  planted gap that closes on update with unrelated findings unchanged. Withheld evidence never
  leaks through views or counts. Report precision, recall, and review actions at equal scope. Record
  the corpus size and update costs with a decision about which steps are worth offering by default.
- Documentation target: Add a Nadra example under [current-state areas](current.md#areas).
```

## Implementation and decisions

`kn_ontology.devtools.nadra` combines the existing snapshot publisher, passage index, reviewed
statements, four map projections, and coverage evaluator. The two synthetic book publications
carry distinct producer citations and page and note locators. The field note adds a proposed
runoff effect. The profile and evaluation cases pin each question, query, expected support, and
curator label. The added bucket-test log supplies one reviewed statement.

The failed first run exposed a missing block ID in the unreadable-page fixture. The locator now
validates, and the run records the undecodable-page diagnostic. The audience replay also checks
that a producer-authored coverage criterion carries no withheld-only concept IDs. The criterion
asks whether the basin has an admitted drainage relationship and can be shared with both audiences.

Keep lexical search as the default and offer reviewed expansion for cross-source evidence.
Offer ranked gap triage when curated expectations are available. Reuse trusted passage
partitions for a one-source update. See the [Nadra handoff](../current/nadra.md).

## Acceptance evidence

Status: accepted.

- `make pilot-nadra-books-and-texts RUN_ID=0016-nadra-final` and the same target with
  `RUN_ID=0016-nadra-replay` passed all seven runtime checks. The 62 deterministic files
  matched byte for byte. Timing and peak allocation measurements are in each run's
  `index-costs.json`. Outputs are under `$DATA_DIR/stage-2/<run-id>/nadra/`.
- Every admitted citation opened its original text. The verified drainage path uses one
  accepted two-book alignment and one accepted topic edge. The test log changed only
  `gauge-verification` from missing to covered. The other five findings retained their exact
  status, explanation, evidence, and record IDs. The initial review still names the original
  finding. The withheld projection matched the control built from only visible statements.
  The broad search had three sources and 11 passages. The narrowed search had two sources
  and seven passages, and the withheld book's unique match and drainage facet disappeared.
  The resolver denied a direct attempt to open a withheld citation. The unreadable control
  yielded unknown input and kept the proposed runoff finding weak.
- Both answer arms used the same four queries and ten-passage cap. Both triage arms checked
  six expectations, used up to three passages per expectation, and followed up on three flags.
  A label replay models a curator who flags any expectation whose lexical results lack the
  full supporting spans. Counts include repeated passage openings across questions and
  expectations. The results measure a synthetic replay of curator judgments and evidence openings.

| Work | Mode | Precision | Recall | Outcome | Passage openings |
| --- | --- | ---: | ---: | --- | ---: |
| Answering | Lexical | 36.4% | 66.7% | 3 of 4 complete | 11 |
| Answering | Maps and lexical | 33.3% | 100% | 4 of 4 complete | 18 |
| Gap triage | Lexical | 66.7% | 66.7% | 2 of 3 actionable | 14 |
| Gap triage | Coverage queue | 100% | 100% | 3 of 3 actionable | 6 |

- The benchmark built the same updated catalog and lexical index from four sources, 12
  passages, and 825 indexed UTF-8 bytes. Both paths produced the same catalog bytes and
  search results for all pinned queries. The update read only the added source. Elapsed
  time is the median of seven alternating warm builds. Peak traced Python allocations
  came from a separate build of each mode, with the snapshot and prior catalog already
  in memory. The benchmark covers indexing on this corpus size.

| Index path | Artifact reads | Final median | Replay median | Peak traced allocation |
| --- | ---: | ---: | ---: | ---: |
| Full build | 4 | 0.682 ms | 0.683 ms | 61,028 bytes |
| One-source update | 1 | 0.313 ms | 0.328 ms | 36,352 bytes |

- `.venv/bin/python -m pytest tests/devtools/test_nadra_pilot.py --tb=short` passed all four
  focused tests. `make ci` passed all 327 tests and the release compatibility check.
  `make lint-md` passed.

## Handoff

`make plan-status` moved from four to three agent tasks, all CLEAR, with zero human tasks.
The capability registry marks `nadra-corpus-organization` shipped for the offline library
handoff. The next agent task is `stage-2-pilot-ss-video-observations`. Nadra owns service
integration and application-level acceptance.
