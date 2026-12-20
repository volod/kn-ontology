# 0021 -- Key scheme core

## Work contract

```markdown
#### key-scheme-core

Producers and applications derive record identities with their own hash rules, and a reference
cannot always show which kind of record it names.

- Serves: `key-scheme` -- [Keys, digests, and typed references](../design/spec.md#keys-digests-and-typed-references)
- Agent status: CLEAR
- Dependencies: The [identifier specification](../design/identifiers.md). The measurements and the
  second model's review are in [record 0020](records/0020-adhoc-key-scheme-specification.md) and KN
  Event Horizon's `docs/impl/records/0124-adhoc-compact-key-study.md`.
- User-visible outcome: One public module validates key input recursively and writes the
  canonical key bytes. It derives a content key in either layout from those bytes or from the
  identity digest, converts between the text and 16-byte forms, reads the kind, and validates a
  typed reference. It also applies the conflict rule. A registry contract holds kinds, recipes,
  normalizers and range allocations, validates producer extensions together with every historical
  allocation, and has a digest.
- Scope boundary: The key module, the registry contract in the extension catalog, recipes for the
  core kinds, typed-reference validation, positive and negative vectors, an independent second
  implementation used only by tests, and the identifier inventory check. Record families keep their
  `2.x` identifiers until `key-scheme-families`. No storage, database or serial policy.
- Data and artifact paths: `src/kn_ontology/`, `src/kn_ontology/contracts/`, `schemas/`,
  `tests/`.
- Execution path: Add the failing positive and negative vectors, the canonical-byte and parser
  refusals, the registry refusals and the ordering check first. Then add the module and the registry
  snapshot with its canonical serialization and digest. Generate the registry schema with
  `make generate-contracts`. Add the inventory check: it records every existing `2.x` identity
  producer with its role and migration disposition, keeps those inventoried derivations as explicit
  transitional allowances, and refuses any undeclared or new unregistered derivation.
- Acceptance gates: G1 to G4 of the identifier specification pass for the core kinds. The second
  implementation reproduces every positive vector, including V1 to V7, and gives the declared
  rejection category and stage for every negative vector. A coverage matrix maps every corner case
  to its owning repository and test, and every row owned here passes. Signed and unsigned
  comparisons order valid keys through kind `0x7FF` identically, and kind `0x800` is refused. The
  task only adds, so the `2.0.0` compatibility baseline still passes. `make ci` passes.
- Documentation target: [Evidence and contracts](current/product-core.md#evidence-and-contracts).
```

## Implementation and decisions

The [public module](../current/product-core.md#content-keys) supports both layouts. The
initial kn-ontology allocations cover concepts, directed relationships, symmetric relationships
and proposals. A concept uses a separate full sense evidence digest. A symmetric relationship
uses a set of two distinct concept keys. The four recipes use layout P. Layout T is exercised by
a test registration with a required immutable instant. Family projection and migration remain
separate work.

The [allocation manifest](../current/product-core.md#allocation-history-and-verification)
includes vectors and a digest of the Unicode 15.0 tables. A local comparison with ICU 78
found zero NFKC_Casefold differences across Unicode 15.0 assigned scalars. No ICU dependency
was added. The compatibility checker already compared extension entries and their exported
bytes individually. Its constant check also compared the length of the tuple of type markers,
which failed on an addition. The regression test now requires an unchanged prefix and checks
appended marker types. The baseline test pins the original nine extension IDs in order.

## Acceptance evidence

Accepted for the core registrations. The original vector tests failed to collect before the
module existed. A planted extension with invalid vectors initially passed registration. The
key space now replays each declared positive and negative vector when loading a registry.

- G1. The [inventory](../../../tests/keys/inventory.tsv) records 386 sites with counts, roles and
  dispositions. The AST check rejected planted derivations, aliases, declarations and an extra
  hash in an allowed function.
- G2. [Independent tests](../../../tests/keys/oracle.py) use their own ASCII writer, time and
  decimal handling, bit strings and parser. The registered vectors, V1 to V7, negative categories
  and stages passed. Signed halves and byte order agreed across codes 1 through 2047. Code 2048
  failed. The [matrix](../current/identifier-coverage.md) covers all 117 cases, including 77
  core cases. The other 40 specify checks at later or external boundaries.
- G3. Forced collisions with fields and retained digests aborted reconciliation before any
  result escaped. Equivalent spellings collapsed. All four attribute policies passed.
- G4. Historical superset checks, a retired kind, reused codes and labels, recipe edits, inserted
  senses, scoped references and both relationship directions passed.
- `make generate-contracts` added only the registry schema. `make check-compatibility` matched
  the unchanged `release-v2.0.0.json`.
- `.venv/bin/python -m pytest tests/keys tests/devtools/test_identifier_inventory.py` passed
  88 tests. `make ci` passed 452 tests and all static checks.
- `make quality` passed with 94.41% coverage, Markdown checks and both distributions after
  allowing the build to use the uv cache. The first sandboxed build reached a read-only cache.
  The current-state example passed under `.venv/bin/python -I` with the extracted wheel first
  on the module path and the project's runtime dependencies.
- `git diff --check` and a separate ASCII and trailing whitespace check on new files passed.

## Handoff

`make plan-status` changed from 3 to 2 agent tasks, all CLEAR. Human tasks stayed at 0.
`key-scheme-families` can start with the inventory and must replace transitional producers and
apply conflict checks at family boundaries. `key-scheme-release` still depends on that migration.
The capability `key-scheme` stays planned until its family and release evaluations pass.
No storage, concurrency, consumer or release gate was claimed for this library task.
