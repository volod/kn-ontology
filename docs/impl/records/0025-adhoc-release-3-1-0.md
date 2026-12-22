# Release 3.1.0

## Work contract

Direct request (2026-12-22) from the owner: prepare the release notes and documentation of `3.1.0`.
The owner reviews the result, then commits, pushes, tags `v3.1.0`, and publishes the release.

The release carries the changes of [record 0024](0024-adhoc-downstream-audit-fixes.md). Consumer
pins stay in their repositories.

## Implementation and decisions

- `pyproject.toml` and `uv.lock` name `3.1.0`, and the README installs `v3.1.0`.
- The version is minor because every change is an addition under the
  [compatibility rules](../current/product-core.md#release-compatibility). The `v3.0.0` baseline
  stays the reference of every 3.x release and is not recaptured.
- The [release notes](../../release-notes.md#310) also name three behaviors a consumer can notice:
  `3.0.0` refuses a `1.1.0` registry, two extension entries share one schema ID, and an
  unregistered label raises another exception class.

## Acceptance evidence

Status: accepted for the prepared release. The owner pushes the commit and tag and publishes the
release.

The tag does not exist yet, so the tag and consumer checks used a scratch clone of the prepared
tree with a local `v3.1.0` tag. Nothing was pushed. Run `$DATA_DIR/release-3.1.0/20261222T195723Z/`,
with captures under `$DATA_DIR/compatibility/20261222T195723Z-cand/`, `-tag/` and `-check/`:

- The wheel and the tagged install give byte-identical captures (SHA-256
  `47c10ccb161720519aee912ae931c7bbda3104aa351029ed9ece37607ff68c06`). The installed wheel matches
  the `v3.0.0` baseline.
- `installed-tests.log`: `tests/keys`, `tests/compatibility`, `tests/devtools/test_compatibility.py`
  and `tests/devtools/test_identifier_inventory.py` pass 121 tests against the installed wheel.
- `consumer.log`: a new uv project resolves `3.1.0` from the tag, builds the planted ontology, and
  derives a key of a planted kind with an archive identity. A `v3.0.0` install refuses that
  project's `1.1.0` registry and raises `KeyError` for an unregistered label, as the notes state.
- `book-ocr.log`: with this source on its import path, book-ocr's `tests/contracts` and
  `tests/knowledge_package` pass 134 tests.
- `make ci` and the parts of `make quality` pass: 482 tests, 94.52% coverage, Markdown lint, zero
  documentation link, spec-plan and research-register findings, and both distributions.

Owner steps:

1. Commit and push, then tag the release commit `v3.1.0` and push the tag.
2. Run `make capture-release REF=v3.1.0` and confirm that its capture has the SHA-256 above.
3. Publish the GitHub release from the `3.1.0` section of the release notes.

## Handoff

The plan had no open task before or after, and no registry status changes. After the release,
book-ocr moves its pin first, then KN Event Horizon.
