# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

## Agent Implementation Tasks

### Evidence-grounded ontology and candidates -- `evidence-grounded-ontology`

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

### Knowledge ordering for linear artifacts -- `linear-knowledge-ordering`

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

## Human-Assisted Tasks

### Project identity -- `project-identity`

#### publish-initial-release

Prepare the first pinned Git release so consumers can depend on the extracted library.

- Serves: `project-identity` -- [Project identity](../design/spec.md#project-identity)
- Agent status: HUMAN-GATED
- Requires: `standalone-release-coverage`
- Dependencies: The owner chooses the version, authorizes the commit and push, and publishes
  the Git release.
- User-visible outcome: A consumer can install `kn-ontology` by its pinned release ref.
- Scope boundary: Verify and publish the standalone package on GitHub. Consumer adoption is
  scheduled in the consuming repositories.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, release ref, and a task record.
- Execution path: Verify CI on the pushed commit. Install the exact Git ref into a clean
  environment and build a planted ontology using the public fixture.
- Acceptance gates: Green GitHub CI on the release commit, a published Git ref, and a successful
  runtime-only install and fixture smoke using that ref.
- Documentation target: [Library interface](current/product-core.md).
