# 0023 -- Key scheme release

## Work contract

```markdown
#### key-scheme-release

book-ocr and the other consumers need one tagged release that names each identifier change.

- Serves: `key-scheme` -- [Keys, digests, and typed references](../design/spec.md#keys-digests-and-typed-references)
- Agent status: CLEAR
- Dependencies: Every record family issues [content keys](current/product-core.md#content-keys),
  and the reviewed [`3.0.0` baseline](../../tests/compatibility/release-v3.0.0.json) was prepared
  in [record 0022](records/0022-key-scheme-key-scheme-families.md). The owner reviews the prepared
  release and pushes the `v3.0.0` tag.
- User-visible outcome: Release `3.0.0` with notes that name every changed identifier, schema
  version, codec and renamed entity note, the `release-v3.0.0.json` compatibility baseline, the
  merged registry snapshot digest, and the reviewed production vectors. The notes state that the
  release ships no migration tool: records of earlier releases are regenerated.
- Scope boundary: The version, release notes, compatibility baseline, wheel build, and installed
  smoke. Consumer pins belong to consumers.
- Data and artifact paths: `pyproject.toml`, `docs/release-notes.md`, `tests/compatibility/`,
  `$DATA_DIR/release-3.0.0/<run-id>/`.
- Execution path: Follow the [release compatibility](../guide/development.md#release-compatibility)
  procedure. Build the wheel, install it in a clean environment, and run the installed smoke, the
  vectors and the compatibility tests against the baseline. Re-capture the baseline from the
  tagged wheel and keep it only when the capture differs in nothing but its install identity.
- Acceptance gates: The installed wheel reports `3.0.0`, passes the reviewed baseline and every
  vector, and a scratch consumer resolves it. The notes map every identifier family to its `3.0.0`
  kind and publish the registry snapshot digest and the reviewed production vectors. `make ci` and
  `make quality` pass.
- Documentation target: [Release compatibility](current/product-core.md#release-compatibility).
```

The owner asked (2026-12-22) to audit the `key-scheme` implementation, prepare the `3.0.0`
release, and remove the task from the plan. The owner pushes the commit and the `v3.0.0` tag
and publishes the release.

## Implementation and decisions

### Audit

The audit compared the key module, registry, inventory and family writers with the
[specification section](../../design/spec.md#keys-digests-and-typed-references), the
[identifier specification](../../design/identifiers.md), and records
[0021](0021-key-scheme-key-scheme-core.md) and [0022](0022-key-scheme-key-scheme-families.md).

- `kn_ontology.keys.CORE` registers 21 kinds, codes `0x001` to `0x015`, all layout P, each with
  one positive and one negative vector. Its digest is
  `7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff`, as record 0022 states.
  Building a `KeySpace` replays all 42 vectors.
- The [inventory](../../../tests/keys/inventory.tsv) declares 414 sites with only the
  `registered`, `keep` and `native` dispositions: 188, 184 and 33, and 9 mixed. No transitional
  allowance remains.
- The `*_ID_PATTERN` constants of the contracts derive from `keys.key_pattern`, so each accepts
  only the codes of its kinds.
  Comparing the `v2.0.0` baseline with the `3.0.0` baseline gave 100 differences. Each one is a
  changed identifier pattern, schema version, removed prefix constant or identity helper, new
  required identity field, or re-keyed output of the key-scheme change. The release notes list
  them.
- Finding: the capability registry still evaluated `key-scheme` by "a migration status for each
  `2.0.0` identifier", which the owner's no-migration decision in record 0022 had withdrawn. The
  row now reads "every record family on the scheme and regenerated without migration".
- Finding: the committed `3.0.0` baseline named install version `2.0.0` because it was captured
  before the version bump. Comparison ignores `identity`, so the check passed. A capture of the
  `3.0.0` wheel differed only in that field, so it replaced the baseline.

No other gap was found. Inputs of the dependent consumers stay in their repositories.

### Release

- `pyproject.toml` and `uv.lock` name `3.0.0`.
- The [release notes](../../release-notes.md#300) cover these: breaking changes, removed names
  and their replacements, and each identifier family with its `2.0.0` form, `3.0.0` kind and
  identifying members. They list the identifiers that keep their form, the schema version of all
  15 families, the text, IRI and note-name codecs, and the renamed entity notes. They publish the
  registry digest, the 21 reviewed positive vector keys, and the upgrade order. They state that
  the release ships no migration tool and that earlier records are regenerated.
- The README installs `v3.0.0`. [Release compatibility](../current/product-core.md#release-compatibility)
  names the current release and the post-tag capture.
- `key-scheme` is `shipped` in the capability registry. Its links go to
  [content keys](../current/product-core.md#content-keys) and the
  [identifier coverage](../current/identifier-coverage.md).

The tag does not exist until the owner pushes it. The installed-wheel, tag and consumer checks
therefore ran in a scratch clone of the prepared tree with a local `v3.0.0` tag, under
`$DATA_DIR`. Nothing was pushed.

## Acceptance evidence

Status: accepted for the prepared release. The owner pushes the commit and tag and publishes the
release.

Final run `$DATA_DIR/release-3.0.0/20261222T154322Z/`, with captures under
`$DATA_DIR/compatibility/20261222T154322Z/` and `20261222T154322Z-check/`:

- `make capture-release-candidate` built `kn_ontology-3.0.0-py3-none-any.whl` (SHA-256
  `f3210377d264cad6d0655648e27af8f746424b9de37947f24116773bc6405666`) and installed it with
  runtime dependencies only. Its capture is byte-identical to
  `tests/compatibility/release-v3.0.0.json`. `make check-compatibility-clean-env` reports a match
  with the baseline.
- `smoke.log`: in a clean Python 3.12.16 environment, `project_info()` reports `3.0.0` from
  `site-packages`. The planted fixture builds `Pulse probe`. `KeySpace()` replays 21 positive and
  21 negative vectors, and `CORE.digest` equals the published digest. The catalogs list the
  published schema versions.
- `installed-tests.log`: with the wheel, pytest and jsonschema in a separate clean environment,
  `tests/keys`, `tests/compatibility`, `tests/devtools/test_compatibility.py` and
  `tests/devtools/test_identifier_inventory.py` pass 118 tests, including the independent oracle.
  `installed-full-tests.log`: the whole suite passes 479 tests against the installed wheel.
- `tag-rehearsal/`: `kn-ontology @ git+file://<scratch clone>@v3.0.0` installs into a clean
  environment, and its probe capture is byte-identical to the baseline. `consumer/` is a new uv
  project with that requirement. `uv add` locks `kn-ontology` `3.0.0` at the tag, and
  `consumer.log` imports it, reports `3.0.0` and the registry digest, and issues a concept key.
- A preliminary run, `20261222T153707Z`, before the README and notes edits, gave the same results.
  Its capture differed from the old baseline only in install identity.
- `make ci` passed with 479 tests, zero documentation link, spec-plan and research-register
  findings, and a match with the baseline. `make quality` passed with 94.50% coverage, Markdown
  lint and both distributions.

Owner steps after the push:

1. Tag the release commit `v3.0.0` and push the tag.
2. Run `make capture-release REF=v3.0.0` and confirm that its capture is byte-identical to
   `tests/compatibility/release-v3.0.0.json`.
3. Publish the GitHub release from the `3.0.0` section of the release notes.

## Handoff

`make plan-status` went from 1 task (1 agent, CLEAR; 0 human) to 0 tasks. `key-scheme` changed
from `planned` to `shipped`. No open task listed `key-scheme-release` in `Requires`. Consumers
move their pins in their own repositories: book-ocr first, under `shared-key-scheme`, and KN Event
Horizon in its `compact-keys` group.
