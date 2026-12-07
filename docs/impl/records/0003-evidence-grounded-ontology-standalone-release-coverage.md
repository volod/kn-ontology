# 0003 -- standalone-release-coverage

## Work contract

```markdown
#### standalone-release-coverage

Exercise the extracted library's remaining paths with synthetic producers before the first
release.

- Serves: `evidence-grounded-ontology` -- [Evidence and contracts](../design/spec.md#evidence-grounded-ontology-and-candidates)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: The standalone test suite checks representative failure paths and
  reaches the full release quality gate without a producer checkout.
- Scope boundary: Add focused deterministic tests of existing Python behavior. Retain the
  existing quality thresholds and published contracts.
- Data and artifact paths: `tests/`, `src/kn_ontology/testing/`, and a task record.
- Execution path: Use the `make coverage` report to exercise uncovered paths with small Markdown
  sources, scheme fixtures, and producer adapters.
- Acceptance gates: `make quality` passes with the existing 90% branch coverage floor.
- Documentation target: [Library interface](current/product-core.md).
```

## Implementation and decisions

Deterministic fixtures cover ambiguous and unresolved apparatus, invalid proposer offsets,
printed entities and mention edges, invalid edge roles and target spans, nested wikilinks,
malformed pinned schemes, lexicon inconsistencies, and all four vault profiles with reviewed
mappings and damaged assets. The tests run directly in the standalone checkout with in-memory
and temporary-file adapters.

The apparatus regression exposed an identity bug. When two equal glossary claims were
different objects, deduplication could leave the second object unbound to its sense. An alias
attached to that claim fell back to ambiguous headword resolution and could produce a new
index concept. Assembly now attaches each claim object to the matching sense. The five schema
exports and coverage configuration retain their original bytes.

## Acceptance evidence

Status: accepted on Python 3.12.16.

- Baseline `make coverage` on Python 3.12.16 passed 82 tests and failed the coverage gate at
  80.50% with branch measurement enabled.
- The new test in `tests/ontology/test_apparatus.py` failed before the identity fix, reporting
  a third concept where the producer claims described two senses. It passes with the fix.
- The first `make quality` after implementation passed 117 tests at 92.47% and passed Markdown
  lint. The sandbox restricted writes to the default uv cache. The build passed when run with
  access to that cache.
- Final `make quality` passed on the updated plan with 117 tests and 92.47% coverage against
  the 90% floor. Markdown lint passed and uv built the source distribution and wheel.
- `make ci`, `make doctor`, and `make run` passed. `make run` printed `Pulse probe`.
- Coverage data and command logs are under `$DATA_DIR/standalone-release-coverage/run.q6TNjg6p/`.

## Handoff

The plan moves from 3 tasks (2 agent, 1 human) to 2 tasks (1 agent, 1 human).
`publish-initial-release` can proceed after owner authorization. The shipped
`evidence-grounded-ontology` capability keeps its existing registry entry. The optional
`evaluate-linear-knowledge-ordering` research task remains open.
