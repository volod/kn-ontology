# 0013 -- Measure graph evidence retrieval

## Work contract

```markdown
#### stage-2-measure-graph-evidence-retrieval (optional)

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: RUN NEEDED
- Research: yes
- Dependencies: A standalone, redistributable fixture with labeled single- and multi-hop evidence.
  Use the [scoped passage index and map traversal](current/knowledge-maps.md).
- User-visible outcome: Maintainers know when reviewed graph expansion helps readers get to the
  evidence within the same retrieval budget.
- Scope boundary: A standalone comparison of library passage retrieval and graph expansion.
  Consumer benchmarks own embeddings, rerankers, answer generation, and application defaults.
- Data and artifact paths: `$DATA_DIR/stage-2/<run-id>/retrieval-eval/` holds the frozen config,
  corpus digest, queries, metrics, and per-query citations.
- Execution path: Run lexical search and reviewed graph expansion at fixed `k=10` with the same
  passage budget. Freeze the held-out split, cost ceiling, and decision rule before scoring.
- Acceptance gates: Report recall@10, all required spans@10, citation validity, latency, and paired
  per-query results. Adoption needs a held-out evidence gain within the cost ceiling and no new
  invalid citations. A valid negative retains baseline retrieval and records why.
- Documentation target: [Current-state areas](current.md#areas) for adopted behavior or the
  [closed-research register](future-research.md) for a negative result.
```

## Implementation and decisions

The original synthetic cases, required exact spans, split assignments, and protocol were fixed
before the first scoring run. The development cases are beacon, kiln, and loom. The held-out
cases are cistern, terrarium, observatory, winch, orchard, and ferry. Each has distinct sources
and reviewed concepts. The English and French passages include a French search alias,
administrative distractors, a withheld source, and a proposed connection.

Both arms use the same ten-passage limit and scoped lexical index. Expansion keeps the first
six lexical hits, considers concepts cited by the first two, and walks up to two roots with
limits of two hops, 12 nodes, and 20 edges per root. It uses up to four graph citations and
backfills from the original lexical ranking. Five warm-up rounds precede 50 timed rounds per
question with alternating method order. The cost ceiling is 5 ms held-out query p95 and 3 ms
incremental p95. Adopt only if both held-out macro recall and the all-required rate improve,
every single-hop case retains its baseline required spans, and no new invalid citation appears.
Citation resolution and index setup are outside the query timing. Macro recall averages each
question's fraction of required exact references found and resolved. The all-required rate counts
questions whose full evidence set resolved.

The adopted entry point is `maps.retrieval.ReviewedExpansion` on a scoped map projection.
It uses the existing lexical index and topic neighborhood and records which node or edge
supplied each graph citation. Lexical search continues to serve existing callers.

## Acceptance evidence

`make measure-graph-evidence-retrieval RUN_ID=0013-retrieval-final` wrote the acceptance
artifacts under `$DATA_DIR/stage-2/0013-retrieval-final/retrieval-eval/`. Snapshot, catalog,
topic map, and questions are pinned in `config.json`. The fixture admitted 129 passages from
32 sources. `paired-results.json` includes the same ten result slots per query and arm.
Every scored citation resolved to the expected source text. Latencies were measured on
Linux x86_64 with Python 3.12.16 and 300 timed samples per held-out arm.

| Split | Method | Macro recall@10 | All required spans@10 | Valid citations | p95 query |
| --- | --- | --- | --- | --- | --- |
| Development | Lexical | 77.8% | 2/3 | 30/30 | 52.8 us |
| Development | Expansion | 100% | 3/3 | 30/30 | 63.6 us |
| Held-out | Lexical | 77.8% | 4/6 | 60/60 | 57.2 us |
| Held-out | Expansion | 91.7% | 5/6 | 60/60 | 74.3 us |

| Held-out question | Required spans found, lexical | Required spans found, expansion |
| --- | --- | --- |
| Cistern | 1/1 | 1/1 |
| Terrarium | 1/1 | 1/1 |
| Observatory | 1/3 | 3/3 |
| Winch | 1/3 | 3/3 |
| Orchard | 2/2 | 2/2 |
| Ferry | 2/2 | 1/2 |

Observatory gained two concept spans. Winch gained a concept span and a statement citation
from a separate passage. Ferry's useful lexical span ranked tenth and expansion moved it
outside the budget. The held-out p95 increase was 17.1 us, within the frozen 3 ms overhead and
5 ms total ceilings. Fixture publication and projection took 78.0 ms, lexical index setup
took 1.04 ms, and the extra lookup tables for expansion took 0.69 ms. The runs support opt-in
use on the synthetic fixture. They leave corpus-scale latency and ranking to consumer evaluation.

The first two attempts stopped during fixture validation. The collection ID was corrected
to match the snapshot contract, and the repeated object labels were qualified by case before
scoring. The first scored run and the final entry point produced identical frozen inputs and
ranked citations.

A separate run with `--reverse` saved evidence under
`$DATA_DIR/stage-2/0013-retrieval-replay/retrieval-eval/`. The frozen inputs matched byte for
byte, and all nine paired results matched after excluding latency fields. The deterministic
replay test repeats this check with a fixed clock. Tests also cover the faceted catalog,
withheld and proposed evidence, exact citation validation, and cost gates.

Accepted. `make ci` passed with 317 tests and matched the release compatibility baseline.
`make coverage` passed at 94.80%, `make lint-md` passed, and `git diff --check` was clean.

## Handoff

Initial `make plan-status` reported 7 agent tasks and 0 human tasks
(`CLEAR=6`, `RUN NEEDED=1`). The plan now lists 6 agent tasks and 0 human tasks
(`CLEAR=6`). The `corpus-index-and-maps` capability remains shipped and now includes
opt-in reviewed passage expansion. No plan task depended on this evaluation.
