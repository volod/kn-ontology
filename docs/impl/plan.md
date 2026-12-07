# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

## Agent Implementation Tasks

No agent tasks are open.

## Human-Assisted Tasks

### Project identity -- `project-identity`

#### publish-initial-release

Prepare the first pinned Git release so consumers can depend on the extracted library.

- Serves: `project-identity` -- [Project identity](../design/spec.md#project-identity)
- Agent status: HUMAN-GATED
- Dependencies: The owner chooses the version, authorizes the commit and push, and publishes
  the Git release. Use the [standalone quality gate](current/product-core.md#verification)
  for release preparation.
- User-visible outcome: A consumer can install `kn-ontology` by its pinned release ref.
- Scope boundary: Verify and publish the standalone package on GitHub. Consumer adoption is
  scheduled in the consuming repositories.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, release ref, and a task record.
- Execution path: Verify CI on the pushed commit. Install the exact Git ref into a clean
  environment and build a planted ontology using the public fixture.
- Acceptance gates: Green GitHub CI on the release commit, a published Git ref, and a successful
  runtime-only install and fixture smoke using that ref.
- Documentation target: [Library interface](current/product-core.md).
