# Development Guide

This guide covers the kn-ontology development workflow. The
[current implementation](../impl/current.md) describes the library interfaces.

## Setup

Install Git, Make, and uv, then run:

```bash
make bootstrap
make doctor
make run
```

The lockfile is committed. After changing dependencies in `pyproject.toml`, run `make lock` and
include the resulting `uv.lock` change.

## Make targets

`make help` lists every target by section. The root `Makefile` includes one file per section from
`make/`: `config.mk` holds the shared variables, and `gates.mk`, `env.mk`, `checks.mk`,
`docs.mk`, `release.mk`, `runs.mk`, and `pilots.mk` hold the targets. Put a new target in the file
of its section, with a `## description` that `make/help.awk` prints.

## Quality workflows

`make ci` is the required fast gate. GitHub Actions runs its explicit alias, `make ci-github`, on
Python 3.12 and 3.13 after `make bootstrap`. It checks formatting, Ruff rules, mypy,
complexity, shell scripts, documentation links, specification and plan integrity, schema exports,
release compatibility, and tests.

`make quality` adds branch coverage, Markdown style, and source/wheel builds. Run it before release
or after changing project infrastructure. `make quality-report` reports files over the 250-line soft
limit without turning cohesion into a numeric failure.

## Direct uv commands

Make targets are the stable workflow. For one-off dependency debugging:

```bash
source scripts/shared/common.sh
kno_load_env
uv <command>
```

This resolves `DATA_DIR`, moves supported tool caches with it, and avoids cross-filesystem link
warnings.

## Runtime artifacts

Write generated data under `$DATA_DIR/<method>/<run-id>/`. Use a stable method name and a unique run
id. Keep fixtures under `tests/` only when they are small, deterministic, safe to publish, and
required for CI.

`.env.example` declares `DATA_DIR=.data`, and relative values resolve against the project root.
Ruff, mypy, pytest, and complexipy caches stay below the same root. `.gitignore` excludes runtime
artifacts, local environments, secrets, caches, and root build outputs without hiding same-named
source subpackages.

## Installed library

`make doctor` checks installed distribution identity. `make run` builds an ontology from the
packaged synthetic Markdown. See the [library interface](../impl/current/product-core.md).

Each replayable run takes `RUN_ID=<run-id>` and writes to `$DATA_DIR/<method>/<run-id>/`. It
refuses a folder that already holds output, writes `report.json` last, and exits nonzero when a
check fails. `kn_ontology.devtools.runner` holds this shared command line.

| Target | Method | Run |
| --- | --- | --- |
| `make replay-source-snapshots` | `snapshots` | [Source snapshot replay](../impl/current/source-snapshots.md#planted-fixture-and-replay-run) |
| `make resolve-evidence-anchors` | `anchors` | [Evidence anchor cases](../impl/current/evidence-anchors.md#planted-fixtures-and-run) |
| `make validate-domain-profiles` | `profiles` | [Profile validation and review](../impl/current/domain-profiles.md#planted-profiles-and-run) |
| `make index-source-passages` | `passages` | [Passage index](../impl/current/passage-index.md#planted-run) |
| `make project-knowledge-maps` | `maps` | [Knowledge map views](../impl/current/knowledge-maps.md#planted-run) |
| `make measure-graph-evidence-retrieval` | `retrieval-eval` | [Retrieval evaluation](../impl/current/knowledge-maps.md#retrieval-evaluation) |
| `make evaluate-coverage-profiles` | `coverage` | [Coverage fixture](../impl/current/coverage-profiles.md#planted-run) |
| `make prototype-ramble-session-space` | `ramble` | [Ramble Session pilot](../impl/current/ramble-session.md) |
| `make pilot-nadra-books-and-texts` | `nadra` | [Nadra pilot](../impl/current/nadra.md) |
| `make pilot-ss-video-observations` | `ss-video` | [ss-video pilot](../impl/current/ss-video.md) |
| `make pilot-fl-op-plan-revisions` | `fl-op` | [fl-op pilot](../impl/current/fl-op.md) |
| `make evaluate-arxiv-int-adapter` | `arxiv-int` | [arxiv-int trial](../impl/current/arxiv-int.md) |

`make check-contracts` compares the committed schemas to the library catalog. Use
`make generate-contracts` after an intentional contract change and review the resulting diff.
A new record family goes in `EXTENSION_FAMILIES`. Changing `FAMILIES` waits for a major release.

## Release compatibility

`make check-compatibility` runs `devtools.compatibility.check`. It captures the installed library
with the probe and compares the capture to the committed
[release baseline](../../tests/compatibility/release-v2.0.0.json). It also checks the committed
schema files against the baseline digests. `--report DIR` keeps `capture.json` and
`findings.json`. The [library interface](../impl/current/product-core.md#release-compatibility)
describes what the capture holds and which changes count as compatible.

The probe modules (`probe.py`, `surface.py`, `outputs.py`, and `vault.py`) import only the
standard library, product modules, and each other. `scripts/release-compatibility.sh` installs into
a new runtime-only environment, loads the probe folder as the top-level `compatibility` package,
and writes a capture:

| Target | Installs | Writes |
| --- | --- | --- |
| `make capture-release REF=<tag>` | A released Git ref | `release-<tag>-py<version>.json` |
| `make capture-release-candidate` | A wheel of the working tree | `release-candidate-py<version>.json` |
| `make check-compatibility-clean-env` | A wheel of the working tree | The check findings and capture |

`PYTHON_VERSION` and `RUN_ID` select the interpreter and the run folder under
`$DATA_DIR/compatibility/`. A minor or patch release never refreshes the baseline to accept a
difference. A major release replaces it: capture the release candidate, commit it as
`tests/compatibility/release-v<version>.json`, set `RELEASE_REF` in
`devtools/compatibility/check.py`, and after tagging confirm that `make capture-release` of the
tag gives the same bytes. To capture more behavior, extend the probe and recapture; the new
capture may differ from the old one only by the added keys.

## Documentation checks

`plan_model.py` reads the capability registry and task metadata. `plan_integrity.py` checks group
placement, lane statuses, required metadata, registry order, and forward-only language.
`plan_dependencies.py` checks open task references across both lanes for unknown IDs, cycles, and
required work that depends on optional work.

`make plan-status` uses `plan_summary.py` to count work and surface lane priority
after filtering tasks whose explicit prerequisites are still open. Contributors verify manual
prerequisites before taking a task.

`make lint-spec-plan` also runs `research_register.py` over the
[closed-research register](../impl/future-research.md). It reports, with the register line:

- a `##` heading that is not a backticked task id followed by ` -- ` and the question;
- a section whose id is still an open task in the plan, or appears twice;
- a missing, repeated, out-of-order, or empty `Question`, `Answer`, `Reopening condition`, or
  `Do not re-run` part. Part headings match without case, and extra `###` subsections are allowed;
- a `- Reopening task:` line that is not a list of backticked IDs, or that names a task not open in
  either plan lane. When the owning task leaves the plan, the check fails until the section is
  updated.

Fenced examples are ignored, so the register header can show the section shape. The plan's
forward-language check does not read the register, which records history by design, and
`make plan-status` does not read it either. Reviewers judge whether a reopening condition is a
number or a change in the world.

`make lint-doc-links` uses `doc_links.py` to validate relative links and heading anchors before a
Git commit is required. Fixtures in `tests/devtools/` exercise the failure cases of every check,
including invalid task graphs, cross-lane scheduling, and refused register shapes, rather than only
asserting that the repository passes.

## Agent instructions

[AGENTS.md](../../AGENTS.md) contains shared rules and points agents to the relevant workflow.
Use repository checks to enforce testable rules and keep detailed procedures in this guide.

- Codex discovers the root policy and supports discovery of narrower instructions along the
  working-directory path. [Codex instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- Claude Code expands the `@AGENTS.md` import in [CLAUDE.md](../../CLAUDE.md).
  Use `/memory` to inspect loaded instructions. [Claude Code memory](https://code.claude.com/docs/en/memory)
- Cursor Agent uses the root policy directly. Contributors can add scoped
  project rules for directory-specific guidance. [Cursor rules](https://cursor.com/docs/rules)
- [GEMINI.md](../../GEMINI.md) routes Gemini contributors to the shared policy.
