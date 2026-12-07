# Evaluate Linear Knowledge Ordering

## Work contract

```markdown
#### evaluate-linear-knowledge-ordering (optional)

Evaluate whether the library can propose a reproducible reading order for a linear artifact
using accepted relations and first mentions.

- Serves: `linear-knowledge-ordering` -- [Knowledge ordering](../design/spec.md#knowledge-ordering-for-linear-artifacts)
- Agent status: CLEAR
- Research: yes
- Dependencies: none.
- User-visible outcome: Evidence for whether a proposed reading order satisfies supported
  relation constraints and links first mentions.
- Scope boundary: Evaluate synthetic artifacts. Preserve source text and offsets, and leave
  public API and contract design to a later specification decision.
- Data and artifact paths: Synthetic fixtures and a task record.
- Execution path: Compare source order and relation-aware order on planted constraints, cycles,
  and ambiguous first mentions.
- Acceptance gates: Record which constraints and links each approach satisfies. Close negative
  if neither reproducible improvement nor an explicit treatment of unresolved cases is possible.
- Documentation target: [Knowledge ordering](../design/spec.md#knowledge-ordering-for-linear-artifacts).
```

## Implementation and decisions

The [repository evaluator](../current/linear-knowledge-ordering.md) assembles existing ontology
records from synthetic body documents and glossary claims. It compares the two orders on the
same set of eligible mentions. A source document moves as a unit, and the relation-aware order
uses source position to break ties between currently eligible units. When the proposal stalls,
the remaining units retain their source order. The report distinguishes actual constraint
violations from the prerequisites that block each unit at the stall.

The first matcher selected `Current pulse` in `Current pulse probe` even though the span also
contained a crossing `Pulse probe` candidate. A failing regression reproduced the spurious
link. The matcher now reports that span as ambiguous and uses the later standalone
`Pulse probe` as the first eligible mention.

## Acceptance evidence

Status: accepted. The relation-aware order reproducibly satisfies more constraints on two
fixtures and reports the unresolved cases with source coordinates.

| Fixture | Source order | Relation-aware order |
| --- | --- | --- |
| Reorderable | Timing module precedes Pulse probe, which precedes Sensor. Both precedences are reversed. | Sensor precedes Pulse probe and Pulse probe precedes Timing module. Both precedences are satisfied. |
| Conflicts | Alpha comes before Beta, satisfying one cycle edge. Rotor precedes Engine and Gauge precedes Instrument. | Instrument now precedes Gauge. The other cycle edge and Engine-before-Rotor remain reversed. |
| Ambiguous | The Sensor-to-Instrument relation lacks an eligible Instrument mention in the body. | The same constraint remains unresolved. |

The reorderable fixture moves the first Pulse probe link from `timing.md[25:36]` to the
accepted alias `probe.md[0:15]` and the first Sensor link from `probe.md[110:116]` to
`sensor.md[0:6]`. Timing module stays linked at `timing.md[0:13]`. In the conflict fixture,
Instrument moves from `gauge.md[19:29]` to `instrument.md[0:10]`. In the ambiguous fixture both
orders skip the marked Sensor, ambiguous Seal, and crossing Current pulse probe, and link
Pinniped, the later Sensor, and the later Pulse probe.

- `PYTHONHASHSEED=1 make --no-print-directory evaluate-linear-knowledge-ordering` and the
  same command with seed 2 produced byte-identical JSON, verified with `cmp`.
- `.venv/bin/python -m pytest tests/devtools/test_linear_ordering.py` passed all 6 tests after
  the overlap fix. The tests check relation statuses, exact links, original evidence offsets
  and locators, and all 24, 120, and 1 permutations of the three fixtures respectively.
  The proposed order reached the maximum satisfaction count on each fixture.
- `make ci` passed all gates with 123 tests. `make quality` passed the coverage and Markdown
  checks with 92.88% coverage against the 90% floor. Its build could not write to the default
  uv cache in the sandbox. `make build` with cache access built the source distribution and wheel.
- Reports, the failing overlap regression, and verification logs are under
  `$DATA_DIR/linear-knowledge-ordering/run.nOSpUili/`.

## Handoff

The plan moves from 2 tasks (1 agent, 1 human) to 1 task (0 agent, 1 human).
The `linear-knowledge-ordering` registry entry links to the synthetic evaluation. The
`publish-initial-release` task remains human-gated.
