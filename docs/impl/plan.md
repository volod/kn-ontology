# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

Each change keeps the released interfaces compatible: `make check-compatibility` compares it to
the [release baseline](current/product-core.md#release-compatibility).

## Agent Implementation Tasks

### Keys, digests, and typed references -- `key-scheme`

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

## Human-Assisted Tasks

No human-assisted tasks are open.
