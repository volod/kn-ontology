# 0005 -- publish-initial-release

## Work contract

```markdown
#### publish-initial-release

Prepare the first pinned Git release so consumers can depend on the extracted library.

- Serves: `project-identity` -- [Project identity](../design/spec.md#project-identity)
- Agent status: HUMAN-GATED
- Dependencies: The owner chooses the version, authorizes the commit and push, and publishes
  the Git release. Use the [standalone quality gate](current/product-core.md#verification)
  for release preparation.
- User-visible outcome: A consumer can install `kn-ontology` by its pinned release ref.
- Scope boundary: Verify and publish the existing standalone package on GitHub with its current
  public API and five schema families. Stage 2 interfaces and consumer pilots follow the release.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, release ref, and a task record.
- Execution path: Verify CI on the pushed commit. Install the exact Git ref into a clean
  environment and build a planted ontology using the public fixture.
- Acceptance gates: Green GitHub CI on the release commit, a published Git ref, and a successful
  runtime-only install and fixture smoke using that ref.
- Documentation target: [Library interface](current/product-core.md).
```

## Implementation and decisions

The owner published the initial Git release as `v1.0.0` at
`c14010b8456a58061c14a8d994dee3b37f655c61`. That tag installs distribution version `0.1.0`.
The Git tag, distribution version, and record schema versions identify different surfaces.
[Published release](https://github.com/volod/kn-ontology/releases/tag/v1.0.0).

## Acceptance evidence

Status: accepted.

- The `ci` push workflow succeeded at the tagged commit.
  [GitHub Actions run](https://github.com/volod/kn-ontology/actions/runs/47800182946).
- `uv venv` with Python 3.12.16 and `uv pip install` of
  `kn-ontology @ git+https://github.com/volod/kn-ontology@v1.0.0` installed the runtime package
  and its dependencies in a clean environment. Package metadata recorded the full release commit.
- An isolated Python import reported version `0.1.0` and assembled the synthetic ontology with first
  concept `Pulse probe`. The environment contained the library and runtime dependencies only.
- Command logs are under `$DATA_DIR/initial-release/verify.jIRqxtGC/`.
- `make ci lint-md plan-status` passed with 123 tests and zero documentation integrity findings.

## Handoff

Stage 2 uses the published release as the baseline for `stage-2-lock-release-compatibility`.
The `project-identity` capability retains its shipped status. The plan moves from 16 tasks
(15 agent, one human) to 13 (13 agent, zero human) across this release closeout and the Stage 2
planning update. The three text integration tasks leave the plan because book-ocr already pins
the library and KN Event Horizon and loc-lm-bench inherit that binding through book-ocr.
