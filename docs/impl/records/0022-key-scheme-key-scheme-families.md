# 0022 -- Key scheme families

## Work contract

```markdown
#### key-scheme-families

Records mix 64-bit and 256-bit identifiers and five hash encodings, some writers merge records by
ID before any conflict check, and review order breaks ties by ID.

- Serves: `key-scheme` -- [Keys, digests, and typed references](../design/spec.md#keys-digests-and-typed-references)
- Agent status: CLEAR
- Dependencies: The [key module and core recipes](current/product-core.md#content-keys),
  [coverage matrix](current/identifier-coverage.md) and
  [identifier inventory](../../tests/keys/inventory.tsv). The inventory covers passages, passage
  revisions, map nodes and edges, coverage findings, graph reference nodes and diagnostic payloads.
- User-visible outcome: Every identifier the inventory finds has a role. Every content-keyed family
  has an explicit recipe with typed fields and canonical member names. A concept's source, label,
  and sense are separate fields, and the sense carries an immutable discriminator, so an inserted
  definition never takes an existing sense's key. Every reference declares its accepted kinds and
  scope. Native Turtle names a concept by
  namespace and text key, and its scheme by a source-specific IRI. A migration tool gives each
  historical identifier a status and, where it resolves, a verified key. A saved review reopens only
  through a verified migration binding with a registered equivalence verifier.
- Scope boundary: Every record family and its schema major version, the conflict rule at every
  dictionary, deduplication and publication boundary, review ordering by causal predecessor rather
  than ID, the SKOS export, vault properties, entity note names, case-insensitive note-name
  checks, the review store, and the migration tool with its crosswalk format. Diagnostic payloads
  that are not valid key input keep a producer-native identifier. Anchors, label-derived note names,
  locators, logical identifiers and integrity digests are unchanged. A source citation stays out of
  logical recipes but still changes the artifacts whose bytes it changes. Consumers migrate in their
  own repositories.
- Data and artifact paths: `src/kn_ontology/`, `schemas/`, `tests/`, `tests/compatibility/`.
- Execution path: Prepare the reviewed `3.0.0` compatibility baseline in the same change as the
  schema and output changes, and keep the `2.0.0` baseline for historical-reader and migration
  tests. Run both checks independently. Add failing fixtures first:
  - scheme keys in each family;
  - a definition inserted before an existing sense;
  - the historical compatibility matrix, including kn-ontology `1.0.0` and `2.0.0` artifacts as
    consumed by book-ocr `1.0.0` and `2.0.0` packages;
  - planted collisions at each boundary;
  - tied review events;
  - a label `alpha#1` beside sense 1 of `alpha`;
  - migration of the planted sources;
  - a saved `2.x` review, one with changed supporting text, and one without.

  Then move each derivation to the key module and run `make generate-contracts`.
- Acceptance gates: The inventory check finds no identity hashed outside the key module, and the
  transitional allowances are gone. Every family of the planted sources validates, repeats byte for
  byte, and passes typed-reference and conflict checks. An inserted definition keeps every
  existing sense key. Review outcomes match the reviewed key-independent baseline, with departures
  reported. The migration tool gives every identifier in the compatibility matrix a status, with no
  ambiguous entry resolved by choice. The unchanged review keeps its verdict, and the changed one
  turns stale. The `3.0.0` baseline and the historical checks both pass. Anchors and label-derived
  note names match `2.0.0`, and the task record lists every renamed entity note. `make ci` passes.
- Documentation target: [Evidence and contracts](current/product-core.md#evidence-and-contracts)
  and the affected [current pages](current.md).
```

### Authorized scope change

During implementation (2026-12-20) the owner directed: "please do not support legacy format. we
have no historical data or dependencies. prefer code clearance and support the new formats and
api only". The task therefore ships no migration tool, crosswalk format, historical codec,
historical compatibility matrix, saved `2.x` review binding, or `2.0.0` historical baseline.
Every other part of the contract stands.

## Implementation and decisions

Open.

## Acceptance evidence

Open.

## Handoff

`make plan-status` before the change: 2 tasks (2 agent, 0 human), all CLEAR.
