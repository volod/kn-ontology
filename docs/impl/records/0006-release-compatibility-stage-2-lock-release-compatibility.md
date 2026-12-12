# 0006 -- stage-2-lock-release-compatibility

## Work contract

```markdown
#### stage-2-lock-release-compatibility

- Serves: `release-compatibility` -- [Release compatibility and consumer bindings](../design/spec.md#release-compatibility-and-consumer-bindings)
- Agent status: CLEAR
- Dependencies: The verified [initial release](records/0005-project-identity-publish-initial-release.md).
- User-visible outcome: A compatible library upgrade preserves the released book binding, and
  applications can adopt extended ontology records explicitly.
- Scope boundary: The public Python surface, default catalog, and record baselines owned by this
  library. Dependency pins, package adaptation, and application acceptance belong to the
  corresponding consumer.
- Data and artifact paths: `tests/`, `schemas/`, `src/kn_ontology/contracts/catalog.py`, and
  `$DATA_DIR/stage-2/<run-id>/compatibility/`.
- Execution path: Capture released catalog metadata, schema digests, and representative outputs
  using public APIs and producer-neutral fixtures. Make the baseline runnable in CI offline.
  Document how consumers coordinate a single library pin and use explicitly versioned extensions.
- Acceptance gates: A clean environment imports the released entry points. The original
  `FAMILIES` order and default export selection, five schema bytes, concept IDs, evidence
  locators, and deterministic fixture outputs match the release. A test detects a changed default
  catalog or schema digest. Wire the same checks into each follow-on contract change.
- Documentation target: [Evidence and contracts](current/product-core.md#evidence-and-contracts).
```

## Implementation and decisions

- `devtools/compatibility/` captures the installed library and compares it to a release. The
  probe (`probe.py`, `surface.py`, `outputs.py`) imports only the standard library, product
  modules, and its own siblings, using relative imports among them. That lets a released install
  load the probe folder from a checkout as the top-level `compatibility` package, so the committed
  baseline is a real capture of `v1.0.0` and not of the working tree. The probe calls only
  interfaces that `v1.0.0` already has.
- The capture has three compared sections. `surface` covers each product module's own public
  names, found by parsing the module source so imported names are skipped. It records kinds,
  class members, constructor and function parameters, enum and literal values, and constants.
  `catalog` covers the `FAMILIES` metadata and default export digests. `outputs` covers concept
  IDs, every ontology evidence span with its locators, and digests of the records, Turtle,
  lexicon flags, each vault file in all four profiles, and the corpus graph for both planted
  sources. It uses producer-neutral vault conventions.
- `compare.py` accepts additions. That includes new keyword parameters with defaults and a
  parameter widening to positional-or-keyword. It reports removals, narrowed or reordered calls,
  changed constants, any change to the default catalog, and changed outputs.
  `contracts.KN_ONTOLOGY_VERSION` is exempt as release identity. Only sections present in the
  baseline are compared.
- `contracts.catalog` gains `EXTENSION_FAMILIES`, which is empty and opt-in, and
  `published_families()`. Repository schema generation and checking cover both groups.
  `schema_exports` now refuses two families that would export one path. The default `FAMILIES`
  and `schema_exports()` output are unchanged; the check proves it.
- `make check-compatibility` joins `ci-checks`, so every follow-on contract change runs it.
  `make check-compatibility-clean-env` and `scripts/release-compatibility.sh` run the probe in
  new runtime-only environments.
- Fixes found while running: rdflib's `URIRef` is a `str` subclass that is unequal to its plain
  JSON string, so the probe now coerces scalar subclasses and compares the capture after a JSON
  round trip. The first single-file probe was 339 lines; the split keeps every module under the
  file-size guideline without losing the ability to run against a release.
- Validator findings (`vault.validate.profiles.ontology_findings`) are not captured. On the planted
  vault they are empty, so a digest would not discriminate much. `stage-2-carry-source-citations`
  owns extending the probe and recapturing if it needs them.

## Acceptance evidence

Status: accepted.

- Release capture: `scripts/release-compatibility.sh capture v1.0.0` installed
  `kn-ontology @ git+file://<checkout>@v1.0.0`, which resolved to
  `c14010b8456a58061c14a8d994dee3b37f655c61`, into new Python 3.12.3 and 3.13.18 environments.
  Those environments held only runtime dependencies: pydantic 2.14.4, rdflib 7.6.0, and pyyaml
  6.0.4. The probe imported all 60 released product modules and 247 public names. The two
  captures differ only in the interpreter identity line. The 3.12 capture is byte-identical to
  the committed baseline `tests/compatibility/release-v1.0.0.json`, which release 2.0.0
  replaced, and was recaptured after the probe split.
- Clean wheel check: `make check-compatibility-clean-env` on Python 3.12 and 3.13 built the
  working-tree wheel and installed it alone. Both reported `Matches the release-v1.0.0.json
  release baseline.` with empty `findings.json`.
- Gate details: the `FAMILIES` order and metadata, the default export selection, the five schema
  digests, the committed schema files, concept IDs, evidence locators, and every output digest
  match. `tests/compatibility/test_release_baseline.py` checks this in-process and through the
  isolated launcher. It also checks that the clean-environment script uses the probe launcher.
- Detection: `tests/devtools/test_compatibility.py` makes the catalog capture report a reordered
  `FAMILIES`, an extension added to the default selection, and a changed schema digest from a
  swapped model. It reports changed committed schema files, surface breaks, and changed concept
  IDs, locators, and vault digests, and passes the additive changes. It also confirms that an
  extension family stays out of the default capture and cannot replace a released schema path.
- Negative control: the CLI against an altered baseline copy exited 1. It named the removed
  name, reordered families, changed export digest, changed concept ID, and schema file bytes.
- `make ci` passed with 136 tests, 13 of them new (123 at release). `make quality` passed with
  92.67% branch coverage, Markdown lint, and the build. `make quality-report` lists no new file
  over the guideline.
- Run evidence is under `$DATA_DIR/stage-2/release-baseline/compatibility/` (first capture and
  negative control) and `$DATA_DIR/stage-2/20261211-final/compatibility/` (final captures, wheel
  checks, and environment freezes).

## Handoff

- Plan: 14 tasks (14 agent, zero human) before; 13 tasks (13 agent, zero human) after.
- `release-compatibility` is now `shipped` and links to
  [Release compatibility](../current/product-core.md#release-compatibility).
- `stage-2-carry-source-citations` and `stage-2-build-source-snapshots` no longer require this
  task. Their dependencies link the release baseline. The snapshot gate names
  `EXTENSION_FAMILIES` and `make check-compatibility`.
- Consumer pin moves and package acceptance stay with book-ocr and its dependents.
