# Identifier Specification

This page is normative. It completes the specification section
[Keys, digests, and typed references](spec.md#keys-digests-and-typed-references) and binds
kn-ontology `3.0.0` and every producer and application that registers kinds with it. A changed
identifier rewrites keys in every table, package, journal, index, and lake file that holds them, so
this page fixes every bit, byte, and character and the behavior in each corner case. Two review
passes by a second model shaped it. kn-ontology record 0020 and KN Event Horizon record 0124 keep
the findings and their dispositions.

## Goals

- **Small.** A key is 16 bytes in every binary store, which narrows keys and every reference to
  them.
- **Local where the data allows.** Day-bucketed keys can improve insert locality and file pruning
  when arrival time correlates with the identifying day. Within a day, inserts stay unordered, and
  occupancy, memory, and pruning depend on the workload and the physical layout.
- **Derivable anywhere.** Any producer, host, or offline node derives the same key from the same
  identifying content. No sequence service or lookup is involved.
- **Self-describing and checkable.** A key shows its kind, so a reference of the wrong kind fails
  without a join.
- **Stable under evolution.** Adding attributes, renaming columns, adding unrelated kinds, or
  widening types never changes a key. Changing what identifies a record is an explicit, verified
  migration.
- **Meaning-neutral.** No decision, winner, or order of events depends on the value of a key.
- **Engine-neutral.** Keys compare, order, and render the same way in PostgreSQL, Iceberg, Parquet,
  Trino, Spark, DuckDB, Java, and Python.

## Measurements

These are single, indicative runs on PostgreSQL 18 with session temporary tables, and Parquet files
written by pyarrow. They set an evaluation baseline, not a budget. KN Event Horizon record 0124
holds the scripts.

| Measurement | Result |
| --- | --- |
| Table and index bytes, 64-hex text key versus 16-byte `uuid` | Text 2.2 to 2.5 times larger; key indexes about 3 times larger |
| 3M referencing rows loaded, text versus `uuid` | 19.0 s versus 7.4 s |
| 5M `uuid` primary-key inserts, random versus time order | 3.3 times slower when the index fits in memory, 10 times slower when it does not; index 28 percent larger |
| Same 5M inserts with day-bucketed keys arriving by day, small buffers | 5.2 s, against 29.4 s random and 2.9 s time-ordered; index as large as random |
| Parquet row groups read per key lookup, out of 32 | 32 for random keys, 1.5 for day-bucketed keys in arrival order, 1 after a sort rewrite |
| Parquet bytes per key, zstd | 34.3 for 64-hex text, 17.6 for UUID text, 16.2 for 16-byte binary, 3.0 for an int64 serial |

## Roles

Every identifying value has exactly one role, and every field declares it.

| Role | Form | Identifies or proves | Example |
| --- | --- | --- | --- |
| Content key | 16-byte UUIDv8 of a registered kind | A record, by its identifying content | Concept, mapping, claim, observation |
| Operation key | A content key whose recipe covers an operation's natural identity, never its payload | One logical operation across retries | An exchange write |
| Identity digest | Full SHA-256 of a record's canonical key bytes (`D`) | Verification material for a content key | Kept where the identifying fields are not |
| Opaque identifier | RFC 9562 UUIDv7, minted once by one authority | An object whose identity outlives its content | A KN object ID, written `kn:<uuid>` |
| Archive identity | A name-based UUID that an existing archive format freezes | One archive capture | KN's UUIDv5 record and fetch IDs |
| Integrity digest | Full SHA-256 of exact bytes | Bytes, never a record | Artifact, published schema, pinned input |
| Version digest | Full SHA-256 of canonical content | A version of content, to detect change | A review target version |
| Journal hash link | Full digest of the exact versioned event projection its journal codec defines. It includes the declared predecessor fields and excludes its own identifier | One journal event; a projection may copy it as an event reference | A trusted decision journal entry |
| Logical identifier | `namespace:path` chosen by its owner | A named thing its owner controls | Logical source ID, field ID |
| Positional locator | Text or numbers into one artifact | A position, not a record | Page and block, character span |
| Producer-native identifier | The producer's value, qualified by source when it leaves | A record in the producer's system | SATCOM row ID, InvenTree key |

Rules for every role:

- Digests of any role are never truncated and never used as content keys.
- A content key identifies. It never proves that bytes are intact; integrity digests over the bytes
  that carry a record do.
- An engine-internal number, such as a serial surrogate, an Iceberg row ID, a file position, or a
  Parquet row index, is never an identifier outside its engine. Any rebuild may renumber it.
- An evidence span is a positional locator unless its own registration makes it a content-keyed
  record.

## Identity recipes

Each kind has an immutable identity recipe in the [registry](#kind-registry). A recipe declares:

- **Canonical members.** Each identifying field has a canonical member name matching
  `[a-z][a-z0-9_]*` by full-string match, mapped explicitly to the producer's stable field ID. That
  field ID may use another grammar, such as KN's `evidence.aliases.claim_key`. No name is inferred,
  shortened, sanitized, or derived from a storage column.
- **Types.** One declared type for every field and collection element. A field that admits several
  types is a discriminated union whose canonical form carries an immutable type discriminator. Two
  alternatives never share a canonical form unless their identity semantics are identical.
- **Presence.** Whether each member is required, and its collection kind: ordered array, set, or
  multiset.
- **Normalizers.** The normalizer of each string field, if any.
- **References.** For each embedded key, its accepted kinds and its scope, as a direct or
  [scoped reference](#canonical-key-bytes).
- **Attribute policy.** The policy for non-identifying attributes: first-seen, writable by one
  declared writer, deterministic aggregation, or refused.
- **Layout.** The layout, and for layout T the time field and its source and precision.

Code projects identifying values into the recipe explicitly. A recipe is never derived by
enumerating the fields of a model, a row, or a table, so a new column, a renamed column, or a new
default never changes identity. An identifying object refuses undeclared members.

Dependencies between record instances are acyclic. A recipe may reference its own kind through a
declared predecessor field, as long as the chain ends at a root and names an instance already
derived. A record never needs its own key, directly or through others. Registration refuses
required recursion that has no terminating case. Ingestion, migration, and replay refuse a missing
predecessor, a self-reference, and a cycle.

A positional identity names its position within an explicitly identified, immutable context. Where a
position can be reused by different content, the recipe includes that context's identity or an
immutable discriminator of the positioned item. A sense ordinal or part index alone is never enough
across revisions that can insert, delete, or reorder items. A review never transfers because new
content occupies an old ordinal. Continuity across a changed context is an explicit, verified
relation.

Normalizers are immutable registrations. Each one pins its algorithm, its mapping tables, its
whitespace definition, and the Unicode data version it uses. Historical derivation uses exactly
those tables on every host, and a runtime Unicode upgrade never changes an existing registration.
A normalizer that changes accepted inputs or outputs is a new registration and needs a new kind. A
normalized field refuses code points that are unassigned in its pinned Unicode version before
normalizing.

| Normalizer | Definition |
| --- | --- |
| `nfc` | Unicode NFC |
| `nfc_casefold` | NFC, then Unicode full default case folding, then NFC |
| `nfkc_casefold` | Unicode NFKC_Casefold |
| `concept_label_v1` | kn-ontology `2.0.0`'s concept-key normalization (see below) |

`concept_label_v1` applies these steps in order:

1. Apply NFC.
2. Map U+2010 through U+2013 to U+002D, U+2018 and U+2019 to U+0027, and U+201C and U+201D to
   U+0022.
3. Apply Unicode full default case folding.
4. Split on runs of Python `str.isspace()` characters and join the non-empty parts with one U+0020.
5. Strip any run of U+0020, U+0009, U+000D, U+000A, comma, full stop, semicolon, or colon from both
   ends.

There is no final NFC, article removal, singularization, or other punctuation folding. The
registration pins the Unicode data and whitespace tables and declares that an empty result is
refused.

## Canonical key bytes

The canonical key bytes `C` are the identifying values of one record, encoded as JSON with the
bytes of Python's
`json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)` over
a validated value.

Validation runs on the complete typed input, in this order, before normalization or collection
deduplication:

1. Refuse undeclared members, duplicate decoded names, invalid scalars, and null collection
   elements.
2. Omit absent or null optional object members recursively.
3. Normalize each declared field exactly once.
4. Deduplicate and sort collections.

The root object has depth 1, each nested object or array adds 1, and scalars add none.

| Item | Rule |
| --- | --- |
| Shape | One object of canonical member names; at most depth 16; at most 65,536 bytes of canonical ASCII with no BOM, trailing newline, or framing. Large content enters through its integrity digest |
| Member order | Sorted by code point. Member names are ASCII, so this equals UTF-16 order |
| Duplicates | Values are built from typed fields, never parsed from arbitrary JSON. A parser that reads key input refuses duplicate names, including duplicates revealed after escape decoding |
| Absence | A required member is present and non-null. An absent or null optional member is omitted. `null` never appears, and a meaningful absence is an explicit field such as a reason code |
| Integers | -(2^53 - 1) to 2^53 - 1, so every JSON reader keeps them exact. A declared large integer is a string matching `0\|-?[1-9][0-9]*`. A boolean is never an integer |
| Decimals | A string matching `-?(0\|[1-9][0-9]*)(\.[0-9]*[1-9])?`, without negative zero. Every zero is `"0"`. Fixed-point digits are written without rounding; trailing zeros are removed only from the fraction, the point goes with them, and one zero stays before the point below magnitude one. Declared digit limits apply after removing insignificant fractional zeros, and an oversized value is refused before it is expanded. `Decimal.normalize()` is never used, because it rounds at the context precision |
| Floats | Refused at any depth, including integral floats such as `1.0`, and NaN and infinities |
| Strings | Unicode scalar values only; a lone surrogate or U+0000 is refused. Short escapes for quotation mark, reverse solidus, backspace, form feed, line feed, carriage return, and tab. Every other value below U+0020 and every value from U+007F up is a lowercase `\uXXXX` escape, with surrogate pairs above U+FFFF. Other printable ASCII, including `/`, is literal |
| Instants | Lexical precision, calendar validity, time of day, and an explicit offset are validated before any conversion that could truncate or infer a zone. A microsecond recipe accepts 0 to 6 fractional digits and writes `YYYY-MM-DDTHH:MM:SS.ffffffZ` in UTC, right-padded to six. A nanosecond recipe accepts 0 to 9 and writes nine; its storage keeps all nine digits. Refused: leap seconds, invalid dates, zone-less times, ambiguous or nonexistent local times, and excess precision |
| Dates | `YYYY-MM-DD`; never an instant. A partial date is `YYYY` or `YYYY-MM` with its precision in its own field |
| Direct reference | A content key's [text form](#text-form) |
| Scoped reference | An object with `key` and `scope`. The recipe declares the scope's members. An edition-pinned reference includes its edition identity in scope; a logical reference excludes edition fields |
| Opaque identifier | Its text form: the owner's prefix, if any, and the lowercase `8-4-4-4-12` UUID |
| Archive identity | Its text form: the archive's prefix, if any, such as `urn:uuid:`, and the lowercase `8-4-4-4-12` UUID of an RFC-variant UUIDv5. Any other spelling or UUID version is refused |
| Native reference | Separate typed fields for source and native value |
| Digest | 64 lowercase hexadecimal characters |
| Bytes | Never embedded directly; the recipe embeds their integrity digest |
| Arrays | Ordered; order and repetition count |
| Sets | Elements equal by their canonical bytes are deduplicated; sorted by unsigned byte order of those bytes |
| Multisets | Sorted by unsigned byte order of canonical element bytes, keeping repetition |

These bytes are not RFC 8785 (JCS): JCS writes UTF-8 and sorts by UTF-16 code units, and this
profile escapes all non-ASCII and DEL.

## Derivation

```text
C = canonical key bytes of the record
D = SHA-256(C)                                        identity digest
H = SHA-256("kn-key/v1" || 0x00 || uint16_be(kind) || D)
key = layout(kind, day, H)
```

`H` domain-separates derivations by kind. The embedded kind code guarantees that keys of different
kinds are distinct even when their selected hash bits coincide. Bits of `H` are taken most
significant first.

Deriving from canonical input needs the kind and `C`. Deriving from retained identity material
needs the kind and `D` for layout P. For layout T it also needs the identifying UTC day, retained
independently, because `D` does not expose it. When the time field is available, the day is
derived from it, and a supplied day must match. A layout T record kept without its identifying
fields keeps `D` and its verified day. A legacy digest without enough provenance, or without a
required day, is not digest-compatible.

Layout P:

| Bits | Width | Content |
| --- | ---: | --- |
| 0-11 | 12 | Kind code, `0x001` to `0x7FF` |
| 12-47 | 36 | `H` bits 0-35 |
| 48-51 | 4 | Version `1000` |
| 52-63 | 12 | `H` bits 36-47 |
| 64-65 | 2 | Variant `10` |
| 66-127 | 62 | `H` bits 48-109 |

Layout T:

| Bits | Width | Content |
| --- | ---: | --- |
| 0-11 | 12 | Kind code, `0x001` to `0x7FF` |
| 12-27 | 16 | Day: whole UTC days since 1970-01-01 of the recipe's time field |
| 28-47 | 20 | `H` bits 0-19 |
| 48-51 | 4 | Version `1000` |
| 52-63 | 12 | `H` bits 20-31 |
| 64-65 | 2 | Variant `10` |
| 66-127 | 62 | `H` bits 32-93 |

Bit 0 is the most significant bit of byte 0, in network byte order. The kind code is
`(byte0 << 4) | (byte1 >> 4)`.

Layout T is eligible only when all of these hold:

- the recipe includes a required, independently identifying instant whose exact value is retained
  and immutable for the record;
- the registration defines that instant's source and precision;
- the kind is append-heavy;
- the registration records a reviewed peak-day volume and lifetime collision budget.

Replay and retry reuse the original instant. A correction of it creates a new identity with an
explicit correction relation. A late arrival uses its identifying day, whatever the ingestion time.
No clock, processing time, default, or partition availability ever stands in for the instant. A time
is never added to a recipe to get layout T. Kinds that admit unknown, partial, or out-of-range
times use layout P unless they refuse those inputs. Kinds whose inputs a public adversary controls,
where an induced batch failure would be unacceptable, also use layout P. Layout T supports days 0 to
65535, which is 1970-01-01 to 2149-06-06, and refuses a time outside them after UTC conversion.

Consequences:

- The kind code stays below `0x800`, so bit 0 is 0, and the variant makes bit 64 equal to 1. Content
  keys therefore sort identically under unsigned byte comparison and under signed comparison of
  their two 64-bit halves, as Java `UUID.compareTo` does.
- For an exact UTC instant, the day equals the integer value of Iceberg's `day()` transform. The
  matching Iceberg month is `12 * (year - 1970) + month - 1` of that UTC date. Iceberg partitions
  on the time column, so a lookup that needs pruning there supplies the time range or partition
  predicate as well as the key. Key-only pruning is an engine optimization that must be shown
  before anyone relies on it. A PostgreSQL table range-partitioned on the key itself prunes on key
  equality alone.
- The nil and max UUIDs cannot occur.

## Text form

The text form is `<label>-<32 hex>`. The label is the kind's registered label, matching
`[a-z][a-z0-9]{0,11}`. The 32 lowercase hexadecimal digits are the whole 128-bit value.

Every regular expression in this page means an exact ASCII full-string match: no leading or trailing
character, including a final newline. A reader performs no trimming, case conversion, Unicode
normalization, or prefix inference. A content-key parser accepts a value only when all of these
hold:

- it matches `[a-z][a-z0-9]{0,11}-[0-9a-f]{32}`;
- the label is registered in the registry snapshot the reader uses;
- the label's code equals the kind code in the value;
- the version bits are `1000` and the variant bits are `10`;
- test kinds appear only when the reader runs in an explicitly selected test mode.

The parser refuses upper case, braces, `urn:uuid:`, hyphenated UUID text, and abbreviated display
prefixes. A bare UUID is accepted only by a separate UUID adapter that a field declares. A legacy
shape is resolved only through a crosswalk or a historical codec, never accepted as a key. Legacy
shapes are:

- `c-`, `r-`, or `q-` with 16 hexadecimal digits;
- a label with 64 hexadecimal digits;
- 64 hexadecimal digits alone;
- a legacy file name ending in `.md`.

Other codecs are separate contracts:

| Codec | Form |
| --- | --- |
| Key in records, exports, logs, and key input | Text form |
| File name of a keyed artifact | Text form plus the artifact's suffix, such as `book-<32 hex>.md`, read by a file-name adapter that tells current names from legacy ones |
| Member path | The producer's directory plus the file name |
| IRI | The owner's namespace plus the text form |
| Engine display | Hyphenated UUID text, for display and queries only |

A reference always carries the key, never a file name, path, or IRI.

## Kind registry

The registry contract lists each kind with:

- code and label, both immutable;
- owner and a precise description of its identity semantics;
- the immutable identity recipe and its layout;
- positive and negative vectors.

Versioned lifecycle metadata sits beside the immutable definition. It holds the status (`active` or
`retired`) and successor kinds, and never mutates the definition.

| Codes | Use |
| --- | --- |
| `0x000` | Never assigned |
| `0x001` to `0x0FF` | kn-ontology |
| `0x100` to `0x1FF` | book-ocr |
| `0x200` to `0x3FF` | KN Event Horizon |
| `0x400` to `0x7EF` | Other producers, allocated on request |
| `0x7F0` to `0x7FF` | Scheme tests, admitted only by a test registry and refused at production publication |
| `0x800` to `0xFFF` | Never assigned, so bit 0 stays 0 |

A registry snapshot is an immutable allocation manifest. It has a versioned canonical serialization,
a full SHA-256 digest, and a fixed enumeration order. It pins its included fields, Unicode data
references, and extension composition.

- Each artifact pins the snapshot that produced its keys. A reader verifies that snapshot. It may
  use a verified compatible superset, in which every referenced registration has the same immutable
  definition.
- A snapshot declares the lowest registry schema version that holds its recipe types: `1.1.0` when
  a recipe has an archive identity, which kn-ontology `3.1.0` and later read, otherwise `1.0.0`. A
  new recipe type therefore never changes the bytes or digest of a snapshot that does not use it.
- Adding unrelated kinds or retiring kinds never re-keys existing records. An incompatible or
  unavailable producing snapshot prevents typed ingestion.
- A changed field, type, normalizer, collection kind, layout, or time policy is a new kind with a
  new code and label, and a migration.
- Codes and labels are never reused or renamed. A display name may change; a label may not, because
  key input embeds it.
- Producer extensions are validated together with the core registry and every historical
  allocation, so two extensions cannot claim one label.
- A production kind is frozen only when its code, label, owner, recipe, field bindings, types,
  collection semantics, absence rules, normalizers, Unicode data, dependency semantics, attribute
  policy, layout, and time policy have been reviewed. It is then published with positive vectors
  and with negative vectors that carry stable rejection categories.

## Typed references and integrity checks

Every field holding a key declares the kinds it accepts. Without a lookup, a reader or writer checks:

- the codec, or the version and variant bits of a binary value;
- that the kind code is one the field accepts, and the declared scope;
- for layout T with the record at hand, that the day equals the day of its time field;
- with the identifying fields at hand, that a fresh derivation equals the key, which detects edited
  identifying fields.

A relational store also checks existence with foreign keys. A polymorphic reference uses typed
association tables, or one column per target kind, never a key inside free JSON. Where a reference
must sit in nested JSON, the recipe declares it, and ingestion and replay validate it recursively. A
lake checks existence and scope with anti-join validation before it publishes.

## Conflicts

Every boundary that creates, deduplicates, or looks up keys validates the proposed record and
derives its canonical identity first. That covers a dictionary insertion, a deduplication step, a
file write, a database write, and a lake publication. On equal keys, it compares the canonical key
bytes, or verified retained identity digests where the bytes are unavailable. No comparison depends
on raw storage spelling, so equivalent normalized strings, permuted sets, and equal instants in other
offsets agree.

| Situation | Behavior |
| --- | --- |
| Equal keys, equal canonical identity | The kind's attribute policy; an exact repeat changes nothing |
| Equal keys, unequal canonical identity | Key conflict: the whole batch fails atomically and nothing changes |
| A record without enough trusted identity material | Quarantined or reported as unverifiable; it cannot establish equality |

A store that keeps a key without its identifying fields keeps `D` beside it on the authoritative
record. References stay 16 bytes. A relational writer runs `INSERT ... ON CONFLICT DO NOTHING`. It
then obtains the visible authoritative row under its declared isolation protocol and protects that
row from concurrent replacement or deletion until the comparison completes. It retries the whole
transaction on a serialization failure, an absent conflicting row, or another visibility failure.

| Event | Probability or cost | Result |
| --- | --- | --- |
| Two random inputs of one layout P kind share a key | n^2/2^111: 4e-16 at one billion keys, 4e-10 at one trillion | Key conflict |
| Two random inputs of one layout T kind share a key on one day | n^2/2^95 for n keys that day: 3e-15 at ten million a day, about 1e-10 over a century at that rate | Key conflict |
| Someone crafts two inputs with one key | About 2^55 hash evaluations (P) or 2^47 (T) | Key conflict for those inputs; a source can stall its own batch |
| Someone targets an existing record's key | Second preimage: about 2^110 (P) or 2^94 (T) | Not feasible |

The scheme promises detection, never absolute uniqueness.

## Meaning independent of key values

A key value never decides meaning, directly or indirectly. That rules out:

- selecting a winner or representative;
- ordering events or choosing a head;
- breaking a tie between equal timestamps;
- forming candidate groups or tolerance clusters;
- choosing a fallback version;
- finding a predecessor;
- first-seen deduplication;
- a database order followed by a limit.

Such a choice uses a causal predecessor, a durable sequence, or a declared rule. When none decides,
the result is an explicit conflict. Sorting by key is allowed only for deterministic serialization
and presentation.

Before re-keying, every historical outcome that depended on key order is inventoried. A verified
historical decision is preserved through its recorded order or a migration binding. Where history
offers no independent order or decision evidence, the outcome becomes an unresolved historical
conflict for review. Migration equivalence compares against the reviewed key-independent baseline
and reports every departure from the original outcomes separately.

## Revisions and occurrences

A content revision and its place in a history are different identities:

| Identity | Meaning | Key input |
| --- | --- | --- |
| Entity | The stable logical thing | Its stable identifying fields |
| Content revision | One exact content of the entity | The entity key and the content's digest |
| Occurrence | One publication of a revision in one named history | The entity key, the history ID, the revision key, and the previous occurrence key, omitted for the first |

Each occurrence belongs to one entity and one explicitly named history. The publication authority
supplies and keeps the history ID. The default history ID is a registered value for the entity;
another independent history needs an explicit new history ID. These rules hold for every history:

- A first occurrence has no predecessor.
- An unchanged head revision reuses its existing occurrence.
- A changed revision appends exactly one occurrence, also when it restores an earlier revision. A
  history of A, then B, then A has two revisions and three occurrences.
- A revision belongs to the named entity, and a predecessor belongs to the same entity and history.
- Verification requires exactly one root and one head for every non-empty history, complete
  predecessor closure, no cycles, and no forks.
- Publication compares and swaps the expected head. A stale writer retries from the verified new
  head.
- A history is an explicit, pinned input, never inferred from a directory listing. A build without
  prior history may start a new history or reproduce a verified first publication. It never
  silently resets an existing history.

## Evolution

| Change | Key policy |
| --- | --- |
| Add a non-identifying field | Unchanged |
| Rename a storage column or a stable field ID's display name | Unchanged; recipes use canonical member names |
| Change documentation | Unchanged |
| Lossless storage type change, such as int to long or a wider decimal scale | Unchanged |
| Add unrelated kinds to the registry | Unchanged |
| Add, remove, or redefine an identifying field | New kind and migration |
| Change a normalizer, its Unicode data, a precision, a collection kind, or the layout | New kind and migration |
| Retire a kind | Historical keys decode; new issuance is refused |
| Split or merge kinds | New kinds with explicit migration relations |
| Replace SHA-256 or the construction | New kinds; the `kn-key/v1` domain tag changes with the construction |

A source citation stays out of logical identity recipes. It may affect the identity of a manifest,
snapshot, or rendered artifact whose declared identifying content includes it. Stable physical
evidence coordinates and label-derived note names are kept where their source content and naming
inputs are unchanged. Keys of references, anchors, and dependent records are re-derived when their
identifying inputs change. Historical anchors stay resolvable through their pinned codec or a
verified migration binding.

## Migration

Legacy identifiers fall into three modes:

| Mode | Condition | Method |
| --- | --- | --- |
| Digest-compatible | The legacy digest is the SHA-256 of exactly the new canonical bytes, with the day for layout T | Convert from the digest |
| Reconstructible | Retained content and translated dependencies rebuild the new key input | Re-derive in dependency order |
| Unrecoverable | Content or a dependency is missing, purged, foreign, or ambiguous | Keep the legacy representation with a status |

Historical journals and archive objects keep their bytes, identifiers, and codecs. Their embedded
legacy identifiers are inventoried, and either translated through scoped crosswalks or interpreted
by historical adapters. An unresolved dependency blocks every new key that needs it. Replay,
suppression, and reference resolution work on retained legacy identities without recovering purged
content.

A crosswalk identifies a legacy entry by producer, contract, version, kind, scope, identifier, and
any provenance needed to disambiguate it. These rules apply:

- Each resolved entry has exactly one verified target, with the new identity digest.
- Several legacy entries mapping to one target need proof of equivalent identity or an approved
  merge relation.
- An ambiguous entry records its candidate targets without choosing one. A missing or unverified
  target omits the new key and digest.
- The status is `exact`, `reconstructed`, `ambiguous`, `unrecoverable`, or `requires_review`.
  Withdrawal and suppression are recorded separately.
- The crosswalk records the source and target registry snapshots, the migration recipe version, and
  the verification evidence. Crosswalks are separate from identity merges and splits.

A migration runs in stages:

1. Freeze the historical codecs, schemas, registry snapshots, validators, and fixtures.
2. Inventory every identifier, nested reference, file name, IRI, and journal dependency.
3. Translate independent identities.
4. Translate dependent identities in recipe order, recomputing every chain that embeds a changed
   key.
5. Translate historical references.
6. Rebuild projections.
7. Verify history.
8. Publish with rollback.

A historical compatibility matrix lists, independently for each historical artifact, its:

- package or contract schema version;
- producer distribution version and Git ref;
- ontology distribution version and Git ref;
- exact contract digests.

Readers verify each artifact against its original pins. Tests cover every identifier family that
each historical artifact actually holds.

Every decision-bearing contract registers a versioned equivalence projection and verifier. A
decision keeps its effect only through a migration binding, which records:

- the original and translated contract and registry identities;
- the targets and their versions;
- the decision digest and the crosswalk digest;
- the verifier version and the digests of the verified projections.

The verifier translates only declared identifier and representation changes. It compares supporting
evidence, source and scheme scope, edition, interpreted values, purpose, authority, predecessor
state, and policy. Missing or changed decision-relevant information makes the decision stale.
Recomputing a digest never manufactures an approval. A historical float field needs a registered
lossless migration rule or a review.

kn-ontology ships no migration tool, crosswalk format, or historical reader. It keeps no records of
earlier releases, so `3.0.0` regenerates every record family
([record 0022](../impl/records/0022-key-scheme-key-scheme-families.md)). A producer that keeps
historical records owns their migration: it supplies a deterministic tool and a crosswalk format
that follow the rules above, and generates crosswalks for private records locally from retained
artifacts. A producer that regenerates its records instead needs neither.

## Storage profiles

| Store | Content key, operation key, opaque identifier | Archive identity and foreign UUIDs | Digests |
| --- | --- | --- | --- |
| PostgreSQL | `uuid`, B-tree primary key or unique index | `uuid`, equality and declared historical enumeration only | `bytea`, length checked as 32 |
| Iceberg | `uuid` (Parquet 16-byte fixed with the UUID annotation) after the engine matrix passes; otherwise `fixed[16]` (same width, no annotation) | `fixed[16]` | `fixed[32]` |
| Standalone Parquet | 16-byte fixed; the file declares which Iceberg profile it follows | 16-byte fixed | 32-byte fixed |
| Avro | A named `fixed` of 16 per kind with a globally unique, immutable full name; a UUID logical annotation only on a tested 16-byte fixed | `fixed` of 16 | Named `fixed` of 32 |
| Arrow | `arrow.uuid` or 16-byte fixed binary | 16-byte fixed binary | 32-byte fixed binary |
| JSON and JSONL records | Text form | Owner's text form | 64 lowercase hex |
| JSON Schema | One alternative per accepted kind, plus parser validation | String with its pattern | 64-hex pattern |
| Elasticsearch, OpenSearch | `keyword` holding the text form, without a normalizer | `keyword` | `keyword` |

A JSON Schema alternative fixes:

- the label and the exact length;
- the first three digits to the kind code;
- digit 13 to `8`;
- digit 17 to `[89ab]`.

Digits are counted from one over the 32 key digits. For the test kind `xa` the pattern is
`^xa-7f0[0-9a-f]{9}8[0-9a-f]{3}[89ab][0-9a-f]{15}$`. An Avro field accepting several kinds declares
its named alternatives, or one registered shared 16-byte type with mandatory runtime kind
validation. Each table pins one representation per schema version. Switching between `fixed[16]`
and `uuid` is an explicit schema migration with a verified rewrite or a replacement table, and the
16 bytes stay. Labels come from views, exports, and adapters, never from a second text column.

PostgreSQL rules:

- A required key column is `NOT NULL` with `CHECK ((valid_key(value)) IS TRUE)`. An optional one
  uses `CHECK (value IS NULL OR (valid_key(value)) IS TRUE)`.
- `valid_key` checks the exact version, the RFC variant, and the permitted kinds. Opaque
  identifiers require an RFC-variant UUIDv7.
- A mixed column accepts exactly its declared union, such as an RFC-variant UUIDv5 or an RFC-variant
  UUIDv8 of one kind.
- `IS TRUE` matters because a check whose expression is null passes, and version extraction returns
  null for a non-RFC variant.
- A unique constraint used by `ON CONFLICT` is not deferrable. Foreign keys may be deferred.
- A hash index cannot enforce uniqueness, so a key never relies on one.

Ordering and byte order:

- Unsigned lexicographic order of the 16 network-order bytes is the portable order.
- Content keys agree under signed comparison too. UUIDv7 values agree only while their top bit is 0,
  which holds until `6429-10-17T02:45:55.328Z`.
- Archive identities and foreign UUIDs never decide precedence, partition ranges, or winners.
  Historical codecs may reproduce an original deterministic enumeration for compatibility. New
  replay order uses a declared capture order or another durable authority-defined order, with
  explicit handling of ties.
- A mixed-endian GUID interface swaps bytes and never converts a key. UUID
  `00112233-4455-8677-8899-aabbccddeeff` has canonical bytes `00112233445586778899aabbccddeeff`. A
  mixed-endian API produces `33221100554477868899aabbccddeeff`, which is never persisted.

Partitioning:

- In PostgreSQL, an authoritative table whose key alone is unique is either unpartitioned or
  partitioned directly on that key column. Its primary key contains every partition-key column.
- A layout T table may be range-partitioned on the key by day or month, with exact integer bounds
  `B(k, d) = ((k << 16) + d) << 100` for 0 <= d <= 65536. A day range `[a, b)` uses
  `[B(k, a), B(k, b))`, and the final exclusive bound is `B(k, 65536)`. Calendar months start on the
  first UTC day and clip at 65536. Bounds are comparison sentinels and need not be valid keys.
  Partitions cover every admitted late-arrival day, or the batch is refused before publication.
- A large layout P table may be hash-partitioned on the key.
- A history table may be partitioned by time while it references an unpartitioned identity table.
- In Iceberg, partition transforms give placement and pruning only. `bucket(N, key)` uses Iceberg's
  own Murmur3. Global uniqueness comes from the lake publication protocol across the whole
  authoritative snapshot, including historical partition specifications.

A lake writer publishes in this order:

1. Pin the authoritative base snapshot and the reference, rights, and suppression snapshots.
2. Stage in a writer-specific location.
3. Validate every record and collapse identical duplicates under the attribute policy.
4. Reject conflicting duplicates.
5. Compare against the base.
6. Validate reference and scope closure.
7. Publish through a serialized writer or a conditional commit that fails if the validated base
   changed.

A retry repeats every check against the new base. Readers see only validated publications, and no
two live authoritative rows share a key. Compaction and partition evolution follow the same rules.
Lake files sort by key and may use Parquet bloom filters on looked-up key columns where readers
support them. Results never depend on bloom filters.

## Lifecycle

- **Merges, splits, and redirects.** Opaque identifiers never change. A merge records a redirect,
  and a split assigns holdings explicitly. Redirect chains resolve without loops, and a split never
  resolves to an arbitrary successor. A content key that embeds an opaque identifier keeps the one it
  was derived with, and reads follow redirects.
- **Equality across nodes.** Nodes derive equal content keys when the full canonical identifying
  input is equal, including embedded opaque identifiers, source identities, provenance, and
  identifying instants. Independent minting or capture can give different keys to observations of
  the same underlying content. A replay of an identical capture reproduces its original keys.
- **Suppression.** Withdrawal and purge are scoped to a capture, a source, a content key, a subject,
  or an audience. A purge removes content and keeps the key in a tombstone. A new capture derives its
  own keys and is checked against every applicable suppression scope before it can become eligible.
  Suppression decisions survive re-keying, restore, and re-ingestion.
- **Rights and privacy.** A key reveals whatever its input reveals to anyone who can guess that
  input, and a full checksum reveals membership in a known collection. Low-entropy personal data
  and secrets are never key input; such records use opaque identifiers with an access-controlled
  mapping. Keys, crosswalks, digests, paths, lake statistics, search indexes, and logs leave a store
  only with the records an audience may see. Where stable equality itself is sensitive, an audience
  gets opaque aliases.
- **Opaque identifiers.** Each opaque namespace has one minting authority. It computes UUIDv7
  milliseconds by exact integer arithmetic from the declared UTC minting instant and refuses negative
  or unrepresentable milliseconds. An issued identifier is never reused, identifiers minted in one
  millisecond stay distinct, and a clock rollback or late observation never causes reuse. No order
  or decision depends on UUIDv7 order: the journal's durable sequence defines event order.
- **Publication.** A publication pointer moves by compare-and-swap on its expected base. Builds stage
  in writer-specific locations.
- **Replay and restore.** The same inputs under the same registry snapshot derive the same keys. An
  incompatible snapshot is a migration, never a silent difference. Restore applies current rights
  and suppression before readers open.

## Release gates

No key is issued and no release ships until every applicable gate passes. The core library owns the
shared implementation and vectors, and shows G1 to G4 for its own registrations. Every extension
owner shows G1 to G4 for its registrations and production boundaries. Each repository shows G5 to
G10 for the historical contracts, stores, publication paths, and rights behavior it owns. A
versioned coverage matrix maps every gate and every corner-case row to a repository, task,
executable test, fixture, and expected result. An engine that is deferred needs an explicit
non-adoption decision and is never described as verified.

| Gate | Passing criterion |
| --- | --- |
| G1 Inventory | Every key, digest, link, native ID, event ID, attribute identity, source-record identity, nested reference, file name, IRI, and locator has a declared role and migration disposition; the check refuses undeclared producers |
| G2 Canonicalization | An independent second implementation reproduces every positive vector byte for byte, and gives the declared rejection category at the declared stage for every negative vector |
| G3 Conflicts | Planted conflicts never merge, overwrite, or redirect at any boundary, including concurrent writers |
| G4 Evolution | Non-identifying edits and unrelated registry additions keep keys; identity changes need a new kind; positional reuse never inherits history |
| G5 Historical compatibility | Every artifact in the historical compatibility matrix replays through a verified reader |
| G6 Semantic equivalence | Decisions, winners, conflicts, lineage, and identity assignments match the reviewed baseline, with departures reported |
| G7 Database integrity | Required and optional key checks, references, partition bounds, and concurrent identical and conflicting writes pass negative tests |
| G8 Lake interoperability | Each adopted engine agrees on bytes, equality, order, and results with statistics on and off |
| G9 Rights and restore | Suppression survives restore, reindex, re-ingest, re-keying, and republication |
| G10 Performance | Declared budgets for the base design hold on logged tables with full validation and conflict checks |

Negative vectors use these rejection categories, which are stable:

| Category | Stage |
| --- | --- |
| `shape.undeclared`, `shape.duplicate`, `shape.depth`, `shape.size`, `shape.member_name` | Input |
| `type.float`, `type.integer_range`, `type.boolean_integer`, `type.union` | Input |
| `absence.required`, `absence.null_element` | Input |
| `string.surrogate`, `string.nul`, `string.unassigned` | Input |
| `decimal.form`, `decimal.limits` | Input |
| `instant.zone`, `instant.precision`, `instant.calendar`, `instant.leap_second` | Input |
| `layout.day_range`, `layout.day_missing`, `layout.day_mismatch` | Derivation |
| `codec.case`, `codec.shape`, `codec.label_kind`, `codec.version`, `codec.variant`, `codec.legacy` | Codec |
| `registry.code_range`, `registry.reuse`, `registry.test_kind`, `registry.unknown_kind` | Registry |
| `reference.kind`, `reference.scope`, `reference.cycle`, `reference.missing` | Reference |

## Corner cases

Every row is covered by a test in the coverage matrix.

Canonical bytes:

| Case | Required behavior |
| --- | --- |
| Same content from two producers or hosts | Same key, one row |
| Fields in another order, nested objects permuted | Same key |
| `1.50`, `1.5`, `1.500` as typed decimals | `"1.5"`, same key |
| `100`, `100.0`, `100.000` as decimals | `"100"` |
| Decimal `0.00100` | `"0.001"` |
| `-0.00` and `0` | `"0"` |
| Two 38-digit decimals that differ in the last digit | Different keys at every context precision |
| Decimal column widened from scale 2 to 4 | Same key |
| Large integer `"01"` or `"-0"` | Refused (`decimal.form`) |
| `1.0`, `1e0`, NaN, or infinity anywhere | Refused (`type.float`) |
| Integer 2^53 | Refused as an integer; a declared large-integer string if the recipe allows |
| `true` where an integer is declared, or `1` where a boolean is | Refused |
| Raw string versus decimal in a declared union | Distinct discriminated forms |
| Absent versus null optional member | Both omitted, same key |
| Empty string versus absent | Different keys |
| Empty set versus absent set | Different keys |
| `[1, 2]`, `[2, 1]`, `[1, 1, 2]` as an ordered array | Three different keys |
| The same three as a set | One key |
| The same three as a multiset | `[1, 2]` and `[2, 1]` are equal; `[1, 1, 2]` differs |
| Nested set of objects with reordered members | Identical canonical bytes |
| Precomposed versus decomposed text without a normalizer | Different keys |
| The same with `nfc` | Same key |
| U+00DF, U+0130, and final sigma U+03C2 with `nfc_casefold` | The pinned registration's output |
| `concept_label_v1` on `,The A` U+2013 `B` U+2019 `s...` | `the a-b's`, the released normalization |
| `concept_label_v1` on U+001C and on a case fold giving decomposed output | The released normalization, with no final NFC |
| Runtime Unicode upgrade | Historical registrations keep their output |
| Unassigned code point in a normalized field | Refused (`string.unassigned`) |
| Lone surrogate or U+0000 | Refused |
| U+007F in a string | Escaped as `\u007f` |
| Supplementary character | Two lowercase `\uXXXX` escapes |
| Member name outside the canonical grammar | Refused (`shape.member_name`) |
| Duplicate member name in parsed input, also after escape decoding | Refused |
| Undeclared member | Refused (`shape.undeclared`) |
| Null collection element | Refused |
| `+02:00` and `Z` for one instant | Same key |
| `2026-12-20T10:00:00.5Z` in a microsecond recipe | Written as `.500000Z` |
| Zone-less, leap-second, or seven-digit timestamp | Refused before parsing |
| Daylight-saving overlap without an offset | Refused |
| Date versus midnight instant | Different types, different keys |
| Exactly depth 16 or 65,536 bytes; then 17 or 65,537 | Accepted; refused |

Identity and evolution:

| Case | Required behavior |
| --- | --- |
| New descriptive column | Keys unchanged |
| Renamed storage column or field display name | Keys unchanged |
| Unrelated kind added to the registry | Keys unchanged |
| Serializer library upgraded | Vectors unchanged |
| Identifying field added | New kind; historical keys still decode |
| Normalizer changed | New kind |
| Retired kind | Reads succeed; new issuance refused |
| Reused code or label, or two extensions with one label | Refused by merged validation |
| Production writer given a test kind | Refused (`registry.test_kind`) |
| Label `alpha#1` versus sense 1 of `alpha` | Different keys |
| New first sense or part inserted | No old key moves to new content; reviews do not transfer; continuity is an explicit relation |
| Scheme edition changed | Edition-pinned references get new keys; logical references keep theirs |
| Symmetric relation endpoints reversed | Same key, by a set-valued endpoint member |
| Directed relation endpoints reversed | Different key |
| Same-kind predecessor chain | Accepted |
| An instance cycle or self-reference | Refused (`reference.cycle`) |
| Citation changed | Logical keys unchanged; artifacts whose bytes change get new revisions |

Derivation and layout T:

| Case | Required behavior |
| --- | --- |
| Layout T derivation from `D` without the day | Refused (`layout.day_missing`) |
| Layout T derivation from `D` with a day that disagrees with the time field | Refused (`layout.day_mismatch`) |
| `1970-01-01T00:15:00+01:00` in a layout T kind | Refused: before day 0 in UTC |
| `2149-06-06T23:30:00-01:00` in a layout T kind | Refused: after day 65535 in UTC |
| Last valid day and the final exclusive bound | Correct routing, no wraparound, for odd and even kind codes |
| Late arrival into an old day | Same key and historical partition |
| Correction of the identifying time across midnight | New key with a correction relation |
| A time parsed by a truncating adapter | Excess precision refused before conversion |

Conflicts, migration, and replay:

| Case | Required behavior |
| --- | --- |
| Planted collision in PostgreSQL | Key-conflict error; no row changes |
| Planted collision inside a dictionary or deduplication step | Conflict, never an overwrite |
| Planted collision in a lake batch | Batch rejected before commit |
| Same canonical identity, different raw spellings | One identity; attribute policy applies |
| Imported key inconsistent with its fields | Refused before review or publication |
| Concurrent writers of one record | One row |
| Concurrent writers of conflicting records | One row and one reported conflict |
| Two independent lake appenders with one new key | Exactly one live authoritative row |
| Concurrent withdrawal during reference validation | Publication retries or fails |
| Legacy digest of exactly the new bytes (layout P) | Conversion equals fresh derivation |
| Legacy digest of other bytes, such as JSON with spaces | Conversion refused; re-derived |
| Legacy `c-` with 16 hex digits | Content or a scoped crosswalk entry required |
| One legacy value in two scopes | Two scoped entries |
| Key that embeds a changed key | Whole dependency chain re-derived |
| Missing or purged dependency | Status `unrecoverable`; no new key fabricated |
| Foreign legacy identifier without a crosswalk | Kept as typed legacy provenance |
| Review target content changed | Review stale; no inherited approval |
| Historical outcome that depended on key order | Preserved by recorded order or binding, or an unresolved conflict |
| Values `0, 1, 2` with tolerance 1 | Grouping invariant under key substitution |
| Journal bytes | Unchanged, verified before and after |
| Restore in another row order | Same records and history |

Objects, history, and retention:

| Case | Required behavior |
| --- | --- |
| UUIDv7 minted twice in one millisecond | Distinct identifiers |
| Clock moved backwards, or a late observation | No reuse; no ordering assumption |
| Pre-1970 instant for UUIDv7 | Refused |
| UUIDv7 values spanning timestamp bit 47 | Unsigned order stays correct |
| Same anchor on two hosts | One identity from the minting authority |
| Merge, split, redirect chain, cycle, retired object | Keys unchanged; resolution explicit, loop-free, never arbitrary |
| History A, B, A | Two revisions, three occurrences |
| Unchanged head published again | No new occurrence |
| Two successors of one occurrence | Refused |
| Predecessor from another entity or history | Refused |
| Build without prior history for an existing history | Refused; never a silent reset |
| Same content captured under a new fetch | Keys follow the full recipe; suppression follows scope |
| Purged content arriving again | Ineligible until a policy decision |
| Restricted record in an unrestricted export | Neither record, key, nor crosswalk entry exported |

Engines, codecs, and files:

| Case | Required behavior |
| --- | --- |
| Each version or variant bit flipped | Refused, including by generated SQL checks |
| Optional PostgreSQL key holding NULL | Accepted |
| Optional PostgreSQL key holding a non-RFC variant | Refused |
| Java `UUID.compareTo` on valid keys through kind `0x7FF` | Same order as bytes |
| Kind code `0x800` or above | Refused (`registry.code_range`) |
| Iceberg bounds over a column of foreign UUIDs | No wrong pruning; such columns are `fixed[16]` |
| Trino, Spark, DuckDB, and PostgreSQL round trips | All 16 bytes and the order kept |
| Iceberg bucket | Iceberg's Murmur3 vectors reproduce |
| Bloom filters on and off | Same results |
| Compaction, rewrite, or partition evolution | Same keys and reference closure |
| Upper-case label or digit, whitespace, final newline, braces, URN, bare UUID, display prefix | Refused by the key parser |
| Label of another kind on valid digits | Refused |
| Key of the right shape in a field of another kind | Refused |
| Current keyed file name | Read by the file-name adapter |
| Legacy `.md` identifier where a key is expected | Refused; only the legacy adapter reads it |
| Two members differing only by case | Refused before writing or extracting |
| CRLF versus LF in a keyed artifact | Written as LF bytes, so revisions stay stable |
| Another UUID version, variant, prefix, or letter case where an archive identity is declared | Refused (`type.union`) |

## Example vectors

The examples use test registrations, admitted only by a test registry:

| Code | Label | Layout | Recipe |
| --- | --- | --- | --- |
| `0x7F0` | `xa` | P | `label` (string), `source_sha256` (digest) |
| `0x7F1` | `xt` | T, time field `observed_at` (microsecond instant) | `observed_at` (instant), `price` (decimal), `subject` (direct reference to `xa`) |
| `0x7F2` | `xs` | P | `label` (string), `tags` (set of strings) |
| `0x7F3` | `xd` | P | `amount` (decimal) |

An implementation reproduces every line. A second model's independent implementation reproduced
V1, V2, V6, and V7.

V1, layout P:

```text
input  {"label":"Perigee","source_sha256":"b763a4d1a88d6e9f5f70aa5f94bd8ff40c49c23669c0bcafa5d023d7c9320d76"}
D      0d7cf71257ece1f6112f478f646e9d188846d831fd60eb4427d28684496d165a
H      6fdfe2360eb45f715e7c64ed02322266d87cda2e5f40d6859e5985be7aeadebd
key    7f06fdfe-2360-8eb4-97dc-579f193b408c
text   xa-7f06fdfe23608eb497dc579f193b408c
```

V2, layout T. The source gave the price `12.50` at `2026-12-20T09:30:00.123456+02:00`, which is day
20807 (`5147`). The key input embeds V1:

```text
input  {"observed_at":"2026-12-20T07:30:00.123456Z","price":"12.5","subject":"xa-7f06fdfe23608eb497dc579f193b408c"}
D      e39a30ac0b3da05df90c66795c0e75c829801623a1ed932224273d6a1d94e51f
H      8f5756a9f765637477d33d243c23779849dd92ab84a2c9aa8a00e554f47a1350
key    7f151478-f575-86a9-bdd9-58dd1df4cf49
text   xt-7f151478f57586a9bdd958dd1df4cf49
```

V3, layout P, non-ASCII text and the set `["b", "a", "b"]`:

```text
input  {"label":"Kyiv \u041a\u0438\u0457\u0432","tags":["a","b"]}
D      b561f1cf2c19afa12817c56d2d591229c4bf3b83b499a6ed9e332c48fe9f00bf
H      2e36fa58703decad9fa50ed2765676835f13dd1b4fe6a0a3ed8b2e95bed6f986
key    7f22e36f-a587-803d-bb2b-67e943b49d95
text   xs-7f22e36fa587803dbb2b67e943b49d95
```

V4 and V5, exact decimals that `Decimal.normalize()` would round to one value:

```text
input  {"amount":"12345678901234567890.123456789012345671"}
key    7f319d50-0e76-8850-883a-c5e054665287
text   xd-7f319d500e768850883ac5e054665287
input  {"amount":"12345678901234567890.123456789012345672"}
key    7f34f755-3eac-8334-8844-df5817a6757a
text   xd-7f34f7553eac83348844df5817a6757a
```

V6, the layout T day boundary, with `price` `"1"` and the V1 subject:

```text
2026-12-19T23:59:59.999999Z  day 20806  xt-7f15146da640826db1e53cacfeb99288
2026-12-20T00:00:00.000000Z  day 20807  xt-7f15147bc1e28e3f8c2a5a6ced9e3522
```

V7 exercises only the private packing primitive, with an unallocated code. It never authorizes
issuance, and `[1,true,null]` is not valid key input. Kind `0x123`:

```text
D      6cd0536974ff4080ac0b296e30328660e9f0630e8027af4a4ac61fa7765bae63
H      2fde2dc1af3f82a12acaa601248fdb3635046535de5cddaf28581c6b611318c6
key    1232fde2-dc1a-8f3f-a0a8-4ab2a9804923
```

Layout T partition bounds for kind `0x7F1`: `B(0x7F1, 0)` is `7f100000-0000-0000-0000-000000000000`,
`B(0x7F1, 65535)` is `7f1ffff0-0000-0000-0000-000000000000`, and the final exclusive bound
`B(0x7F1, 65536)` is `7f200000-0000-0000-0000-000000000000`.

## Boundary

This page defines values, recipes, encodings, and conflict rules. It does not choose an
application's tables, indexes, partitions, or retention; those follow the storage profiles and each
application's measured gates. It defines no signature, authentication, or encryption: a key is an
identity, not an access secret or a proof of integrity. Logical identifiers, positional locators,
producer-native identifiers, and source citations keep their own forms.
