# 0014 -- Evaluate coverage profiles

## Work contract

```markdown
#### stage-2-evaluate-coverage-profiles

- Serves: `knowledge-coverage` -- [Knowledge coverage and gaps](../design/spec.md#knowledge-coverage-and-gaps)
- Agent status: CLEAR
- Dependencies: The [scoped map and passage interfaces](current/knowledge-maps.md).
- User-visible outcome: A curator gets an explainable queue of missing, weak, disputed, or
  unresolved coverage items and can retain the reason for a verdict.
- Scope boundary: Scoped checks, comparable finding history, and deterministic triage. Producers
  choose the pinned scheme and write the questions, applicability rules, and evidence criteria.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/coverage/`.
- Execution path: Plant covered and missing expectations, conflicts, unrelated questions,
  ambiguous cross-source links, and an unreadable source. Compare two corpus snapshots.
- Acceptance gates: Every planted finding has the expected status, scope, reason, and evidence
  trail. Partial input and unknown identity stay distinct from a scoped absence. Findings disclose
  only admitted evidence and the supplied completeness state. A later verified source closes the
  expected gap while the original verdict remains auditable.
- Documentation target: Add coverage and review docs under [current-state areas](current.md#areas).
```

## Implementation and decisions

Coverage has explicit concept, relation, identity, and phrase criteria pinned to the domain
profile. Admission reuses the knowledge map scope. Completeness is evaluated per supplied
catalog. Relation coverage uses active scoped conflict pairs, including an unqualified statement
that disputes a qualified match. A review serializes the original finding and basis, and
comparisons keep both finding IDs. The profile, report, and review are opt-in schema families.

## Acceptance evidence

The initial and final `make evaluate-coverage-profiles` runs passed. The final run used
`RUN_ID=0014-coverage-final` and wrote to `$DATA_DIR/stage-2/0014-coverage-final/coverage/`.
It compared ten curator-labeled expectations across two snapshots, with declared partial
and unreadable input controls. All 40 verdicts matched the labels. Every cited span reopened
as its exact source text. Withheld statements and alignments produced the same original
report as explicitly removing them. All outputs replayed byte for byte in the reverse-order
test. The original review retains the missing calibration verdict and its original snapshot,
and the later verification changes only that status to covered.

| Evaluation | Queue size | Total expectations | Precision | Recall |
| --- | --- | --- | --- | --- |
| Original | 5 | 10 | 100% | 100% |
| Later | 4 | 10 | 100% | 100% |
| Declared partial | 5 | 10 | 100% | 100% |
| Unreadable input | 5 | 10 | 100% | 100% |

Focused tests exercise exact citations, schema validation, deterministic replay, disputes
across qualified and unqualified statements, and comparison and review integrity.

Accepted. `make ci` passed all 320 tests and matched the release compatibility baseline.
`make coverage` passed at 94.56%, `make lint-md` passed, and `git diff --check` was clean.

## Handoff

The initial plan listed 6 agent tasks, all CLEAR, and 0 human tasks. The updated plan lists
5 agent tasks, all CLEAR, and 0 human tasks. The registry marks `knowledge-coverage` shipped,
and the Nadra pilot now links to the available coverage evaluator as a dependency.
