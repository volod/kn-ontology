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

Every content-keyed family now issues `kn-key/v1` layout P keys through the
[key module](../current/product-core.md#content-keys). Allocations 5 to 21 join the four core
kinds, each with an explicit recipe of typed canonical members, one positive vector and one
negative vector. Each record carries the fields its recipe names, so its validator re-derives every
key and refuses a mismatch. Families whose records changed moved to schema version `2.0.0`, and
their `1.0.0` schema files were removed. Term candidates, domain profiles, coverage profiles and the
key registry carry no key and kept `1.0.0` with unchanged bytes.

Decisions:

- **Concepts.** The sense member is the version digest of the sense's own printed definition with
  whitespace collapsed, the rule assembly already used to merge repeated definitions. `sense` and
  `key` only number senses for display. The concept key also takes the source checksum, as before.
  An inserted definition therefore keeps every existing sense key only within one source identity.
- **Mappings.** The float score left the identity. A `support_sha256` digest of both labels, the
  matched forms and contexts and each evidence block's exact text keeps decisions bound to the
  exact supporting text, which the 2.x identity achieved by hashing the whole record.
- **References and statements.** Media ticks and timebases enter as large integers because exact
  fractions exceed 2^53 (the ss-video subtick case). A float literal enters as the decimal of its
  shortest round-trip text, and times as a date or instant union.
- **Snapshots and maps.** The snapshot key takes the base as a declared same-kind predecessor and a
  version digest of the rest of the manifest. Map node parts are an ordered string array, because
  they mix logical identifiers and keys.
- **Producer-native identifiers.** A payload that is no valid record keeps `payload-` and the
  version digest of its JSON. Anchors and profile validation share `contracts.anchors.payload_id`.
- **Conflicts.** `keys.Ledger` admits an exact repeat of canonical bytes and `keys.admit` an equal
  keyed row; anything else is `identity.conflict`. The book's concepts, proposals and relationships,
  graph reference nodes, corpus hubs, anchor outcomes, statement evidence, map nodes and edges,
  decision logs and passage catalogs refuse planted collisions. Map nodes and edges were
  overwritten by key before.
- **Review order.** A decision names its causal predecessor in `previous`, which its key includes.
  `decision_order` walks one chain and raises `ReviewOrderError` for a fork, a missing
  predecessor or several roots. `save_statement_decision` refuses a decision written against an
  older head. `build_statement_set` orders the complete log before setting aside decisions about
  inputs it did not admit, so filtering leaves no gap. Fixtures record logs with
  `testing.statements.chained`; the map fixture records hidden material after visible material so
  an audience's log stays a prefix of the full log and its decision keys match a clean build.
- **Key-independent limits.** Map neighborhoods and reviewed retrieval expansion kept nodes, edges
  and roots in key order under a budget. They now rank by node kind, label and logical record ID,
  and by passage source and ordinal.
- **Views.** Concept and entity IRIs are the namespace and the key's text form. Scheme, class and
  property IRIs stay source-specific. Entity notes are named `<entity key>.md`. Taxonomy note
  names keep their 1.0.0 digests through `keys.name_digest`. Note names are compared without case,
  `apply_profile` refuses paths that differ only by case, and validation reports them.
- **Inventory.** Every call into the key module is an inventoried site. The check accepts only the
  dispositions `registered`, `keep` and `native`, and refuses a hash primitive outside `keys/` that
  computes anything but an integrity digest.
- **Baseline.** The reviewed [`3.0.0` baseline](../../../tests/compatibility/release-v3.0.0.json)
  was captured from a clean runtime-only wheel install and replaced the `2.0.0` baseline.
- **Portable consumer.** The fl-op exchange verifier, which uses only the Python 3.10 standard
  library, now rebuilds `rev` and `ref` keys from the identifier specification and matches the
  library.

Per the owner's direction, the specification section now states that `3.0.0` regenerates every
family and ships no migration tool, crosswalk or historical reader. The
[coverage matrix](../current/identifier-coverage.md) marks the migration-only rows as not adopted
and maps the family rows to their tests. `key-scheme-release` no longer promises a migration tool.

## Acceptance evidence

Accepted, with the authorized scope change above.

- Inventory: `tests/devtools/test_identifier_inventory.py` passes with 414 declared sites (188
  `registered`, 184 `keep`, 33 `native`, 9 mixed). Every hash primitive outside `keys/` is an
  integrity digest. Planted tests refuse a transitional disposition, a hashed identity outside
  the key module, and new derivation sites.
- Vectors: the independent oracle in `tests/keys/oracle.py` reproduces the positive vector and
  the negative category and stage of all 21 kinds. The registry digest is
  `7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff`.
- Families: `tests/keys/test_families.py` runs the anchor, coverage, map, passage, statement and
  snapshot runs twice and the default pipeline twice. Every output repeats byte for byte, holds
  no 1.0.0 or 2.0.0 identifier shape, and every key-shaped value parses as a registered kind.
  Forced collisions of `c`, `r`, `q`, `m`, `refc`, `hub`, `ref`, `pass`, `node`, `edge`, `dec`
  and `rev` fail at their boundaries.
- Senses: `tests/ontology/test_keys.py` shows that an inserted definition keeps both existing
  sense keys while their display ordinals move, that `Alpha#1` beside two senses of `Alpha` gives
  three keys, and that a single definition keeps its key when a second is printed.
- Reviews: `tests/profiles/test_review.py` covers tied events under three reviewer names (three
  sets of keys), forks, missing predecessors, several roots and stale writers. The session and
  observation logs give the same states and refusals as the key-independent baseline of
  decision-time order with ties in recorded order, so no outcome departed.
  `tests/taxonomy/test_decisions.py` shows that a saved verdict keeps applying to the unchanged
  reading and misses the mapping after one word of the definition changes.
- Views: before the `2.0.0` baseline was retired, the planted outputs were compared with it.
  Evidence locators, every vault note path in all four profiles and every validator finding were
  identical. The planted compatibility sources print no typed entity, so no baseline note was
  renamed. The vault test fixture renames its one entity note:

  | Entity | `2.0.0` note | `3.0.0` note |
  | --- | --- | --- |
  | DPI | `ontology/entities/d401ce62841c2c8e14b18c4f662613b31903e76517a614c5247224ab15ade15f.md` | `ontology/entities/entity-00608ce3d46b870d8f82fbda0ed6eaa0.md` |

- Baseline: `make capture-release-candidate` captured the working tree in a clean environment; it
  matched the development capture with no finding, and a second capture after the last API change
  differed only in the reviewed signatures of `proposal_identity`, `admit` and `case_collisions`.
  `make check-compatibility` matches `release-v3.0.0.json`.
- Gates: `make ci` passed with 479 tests. `make quality` passed with 94.50% coverage, Markdown
  lint and both distributions.

## Handoff

`make plan-status` changed from 2 to 1 agent task, CLEAR. Human tasks stayed at 0.
`key-scheme-release` has no open `Requires`. The capability `key-scheme` stays planned until the
release passes. Consumers adopt the keys in their own repositories: book-ocr under
`shared-key-scheme`, KN Event Horizon in `compact-keys`.
