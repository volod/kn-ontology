# Identifier coverage v1

The [identifier specification](../../design/identifiers.md#release-gates) owns the fixtures and
expected outcomes. For the core rows run
`.venv/bin/python -m pytest tests/keys tests/devtools/test_identifier_inventory.py`. The family
rows name their test modules.
The matrix test compares every row with the specification and resolves the core test names.
Core test names below are relative to `tests/keys/test_*.py`. Each function constructs the
indicated input or reads it from the registry, [fixtures](../../../tests/keys/fixtures.py) or
the specification. The second implementation is [oracle.py](../../../tests/keys/oracle.py).

| Owner | Repository and task | Verification boundary |
| --- | --- | --- |
| Core | kn-ontology `key-scheme-core` | Executable here. Checks values, typed references, immutable allocations and atomic in-memory deduplication. |
| Family | kn-ontology `key-scheme-families` | Executable here. Checks every record family, its dictionary and publication boundaries, review order and vault names. |
| None | kn-ontology `key-scheme-families` | Not adopted. kn-ontology keeps no records of earlier releases, so `3.0.0` regenerates every family and ships no crosswalk, historical reader or migration tool ([record 0022](../records/0022-key-scheme-key-scheme-families.md)). |
| Book | book-ocr `adopt-kn-ontology-keys` | Pending package, member and file codecs. |
| Contract | KN Event Horizon `compact-key-contract` | Pending generated checks. |
| KN | KN Event Horizon `compact-key-adoption` | Pending database, journal, object, history, retention and publication checks. |
| Clock | KN Event Horizon `uuid7-integer-timestamp` | Pending opaque authority checks. |
| Ties | KN Event Horizon `key-independent-tie-breaks` | Pending grouping and decision replay. |

For pending work the test column specifies an acceptance test to run at that boundary. These
rows carry no execution claim. kn-ontology adopts no database or lake engine. PostgreSQL,
Iceberg, Parquet, Trino, Spark and DuckDB checks require the adopting application's own gate.
The signed comparison uses the Java algorithm in Python. No JVM run is implied. Day tests
check the value and bounds. Physical routing and correction records belong to KN. SQL must
repeat the flipped-bit cases. The family writers repeat the conflict and evolution cases in
`tests/keys/test_families.py`, `tests/ontology/test_keys.py` and `tests/profiles/test_review.py`.

| Gate | Owner | Fixture and test | Pass condition |
| --- | --- | --- | --- |
| G1 | Core | `tests/devtools/test_identifier_inventory.py` with the inventory and planted producers | Every site declared and no new allowances |
| G2 | Core | `test_registered_vectors`, `test_spec_v1_to_v7`, `test_negative_input`, `test_rejection_stages`, `test_bad_codec` | Equal bytes and keys or equal category and stage |
| G3 | Core | `test_conflict`, `test_attributes` with forced equal keys | No partial update |
| G4 | Core | `test_evolution`, `test_extensions`, `test_retirement`, `test_new_recipe` | Stable keys and no reuse |
| G5 | None, Book | Replay 1.x and 2.x fixtures and check scoped crosswalks | Every historical identifier classified; not adopted here |
| G6 | Family, Ties | `tests/profiles/test_review.py`, `tests/taxonomy/test_decisions.py` with tied, forked and changed reviews | Causal order or an explicit conflict; outcomes equal the key-independent baseline |
| G7 | Contract, KN | Race identical and conflicting inserts and check nullable references | One authoritative row and no dangling key |
| G8 | KN | Round-trip binary fixtures with statistics on and off in each adopted engine | Identical order, bytes and results |
| G9 | KN | Restore suppressed captures and repeat publication | No restricted material escapes |
| G10 | KN | Repeat the logged validated load against declared time and space budgets | Both budgets hold |

## Cases

| No. | Owner | Test | Fixture | Expected result |
| --- | --- | --- | --- | --- |
| 1 | Core | `test_conflict` | Same content from two producers or hosts | Same key, one row |
| 2 | Core | `test_collections` | Fields in another order, nested objects permuted | Same key |
| 3 | Core | `test_decimals` | `1.50`, `1.5`, `1.500` as typed decimals | `"1.5"`, same key |
| 4 | Core | `test_decimals` | `100`, `100.0`, `100.000` as decimals | `"100"` |
| 5 | Core | `test_decimals` | Decimal `0.00100` | `"0.001"` |
| 6 | Core | `test_decimals` | `-0.00` and `0` | `"0"` |
| 7 | Core | `test_exact_decimals` | Two 38-digit decimals that differ in the last digit | Different keys at every context precision |
| 8 | Core | `test_decimals` | Decimal column widened from scale 2 to 4 | Same key |
| 9 | Core | `test_types` | Large integer `"01"` or `"-0"` | Refused (`decimal.form`) |
| 10 | Core | `test_negative_input` | `1.0`, `1e0`, NaN, or infinity anywhere | Refused (`type.float`) |
| 11 | Core | `test_types` | Integer 2^53 | Refused as an integer; a declared large-integer string if the recipe allows |
| 12 | Core | `test_types` | `true` where an integer is declared, or `1` where a boolean is | Refused |
| 13 | Core | `test_types` | Raw string versus decimal in a declared union | Distinct discriminated forms |
| 14 | Core | `test_collections` | Absent versus null optional member | Both omitted, same key |
| 15 | Core | `test_collections` | Empty string versus absent | Different keys |
| 16 | Core | `test_collections` | Empty set versus absent set | Different keys |
| 17 | Core | `test_collections` | `[1, 2]`, `[2, 1]`, `[1, 1, 2]` as an ordered array | Three different keys |
| 18 | Core | `test_collections` | The same three as a set | One key |
| 19 | Core | `test_collections` | The same three as a multiset | `[1, 2]` and `[2, 1]` are equal; `[1, 1, 2]` differs |
| 20 | Core | `test_collections` | Nested set of objects with reordered members | Identical canonical bytes |
| 21 | Core | `test_unicode` | Precomposed versus decomposed text without a normalizer | Different keys |
| 22 | Core | `test_unicode` | The same with `nfc` | Same key |
| 23 | Core | `test_unicode` | U+00DF, U+0130, and final sigma U+03C2 with `nfc_casefold` | The pinned registration's output |
| 24 | Core | `test_unicode` | `concept_label_v1` on `,The A` U+2013 `B` U+2019 `s...` | `the a-b's`, the released normalization |
| 25 | Core | `test_unicode` | `concept_label_v1` on U+001C and on a case fold giving decomposed output | The released normalization, with no final NFC |
| 26 | Core | `test_unicode` | Runtime Unicode upgrade | Historical registrations keep their output |
| 27 | Core | `test_unicode` | Unassigned code point in a normalized field | Refused (`string.unassigned`) |
| 28 | Core | `test_negative_input` | Lone surrogate or U+0000 | Refused |
| 29 | Core | `test_unicode` | U+007F in a string | Escaped as `\u007f` |
| 30 | Core | `test_unicode` | Supplementary character | Two lowercase `\uXXXX` escapes |
| 31 | Core | `test_negative_input` | Member name outside the canonical grammar | Refused (`shape.member_name`) |
| 32 | Core | `test_negative_input` | Duplicate member name in parsed input, also after escape decoding | Refused |
| 33 | Core | `test_collections` | Undeclared member | Refused (`shape.undeclared`) |
| 34 | Core | `test_collections` | Null collection element | Refused |
| 35 | Core | `test_instants` | `+02:00` and `Z` for one instant | Same key |
| 36 | Core | `test_instants` | `2026-12-20T10:00:00.5Z` in a microsecond recipe | Written as `.500000Z` |
| 37 | Core | `test_negative_input` | Zone-less, leap-second, or seven-digit timestamp | Refused before parsing |
| 38 | Core | `test_negative_input` | Daylight-saving overlap without an offset | Refused |
| 39 | Core | `test_types` | Date versus midnight instant | Different types, different keys |
| 40 | Core | `test_limits` | Exactly depth 16 or 65,536 bytes; then 17 or 65,537 | Accepted; refused |
| 41 | Core | `test_evolution` | New descriptive column | Keys unchanged |
| 42 | Core | `test_evolution` | Renamed storage column or field display name | Keys unchanged |
| 43 | Core | `test_extensions` | Unrelated kind added to the registry | Keys unchanged |
| 44 | Core | `test_spec_v1_to_v7` | Serializer library upgraded | Vectors unchanged |
| 45 | Core | `test_new_recipe` | Identifying field added | New kind; historical keys still decode |
| 46 | Core | `test_new_recipe` | Normalizer changed | New kind |
| 47 | Core | `test_retirement` | Retired kind | Reads succeed; new issuance refused |
| 48 | Core | `test_extensions` | Reused code or label, or two extensions with one label | Refused by merged validation |
| 49 | Core | `test_order` | Production writer given a test kind | Refused (`registry.test_kind`) |
| 50 | Core | `test_evolution` | Label `alpha#1` versus sense 1 of `alpha` | Different keys |
| 51 | Core | `test_evolution` | New first sense or part inserted | No old key moves to new content; reviews do not transfer; continuity is an explicit relation |
| 52 | Core | `test_references` | Scheme edition changed | Edition-pinned references get new keys; logical references keep theirs |
| 53 | Core | `test_evolution` | Symmetric relation endpoints reversed | Same key, by a set-valued endpoint member |
| 54 | Core | `test_evolution` | Directed relation endpoints reversed | Different key |
| 55 | Core | `test_chain` | Same-kind predecessor chain | Accepted |
| 56 | Core | `test_chain` | An instance cycle or self-reference | Refused (`reference.cycle`) |
| 57 | Core | `test_evolution` | Citation changed | Logical keys unchanged; artifacts whose bytes change get new revisions |
| 58 | Core | `test_day` | Layout T derivation from `D` without the day | Refused (`layout.day_missing`) |
| 59 | Core | `test_day` | Layout T derivation from `D` with a day that disagrees with the time field | Refused (`layout.day_mismatch`) |
| 60 | Core | `test_day` | `1970-01-01T00:15:00+01:00` in a layout T kind | Refused: before day 0 in UTC |
| 61 | Core | `test_day` | `2149-06-06T23:30:00-01:00` in a layout T kind | Refused: after day 65535 in UTC |
| 62 | Core | `test_last_day` | Last valid day and the final exclusive bound | Correct routing, no wraparound, for odd and even kind codes |
| 63 | Core | `test_last_day` | Late arrival into an old day | Same key and historical partition |
| 64 | Core | `test_last_day` | Correction of the identifying time across midnight | New key with a correction relation |
| 65 | Core | `test_instants` | A time parsed by a truncating adapter | Excess precision refused before conversion |
| 66 | KN | Compare committed rows after colliding transactions | Planted collision in PostgreSQL | Key-conflict error; no row changes |
| 67 | Core | `test_conflict` | Planted collision inside a dictionary or deduplication step | Conflict, never an overwrite |
| 68 | KN | Race two staged publications against the pinned base | Planted collision in a lake batch | Batch rejected before commit |
| 69 | Core | `test_conflict` | Same canonical identity, different raw spellings | One identity; attribute policy applies |
| 70 | Core | `test_references` | Imported key inconsistent with its fields | Refused before review or publication |
| 71 | KN | Compare committed rows after colliding transactions | Concurrent writers of one record | One row |
| 72 | KN | Compare committed rows after colliding transactions | Concurrent writers of conflicting records | One row and one reported conflict |
| 73 | KN | Race two staged publications against the pinned base | Two independent lake appenders with one new key | Exactly one live authoritative row |
| 74 | KN | Race two staged publications against the pinned base | Concurrent withdrawal during reference validation | Publication retries or fails |
| 75 | Core | `test_digest_provenance` | Legacy digest of exactly the new bytes (layout P) | Conversion equals fresh derivation |
| 76 | Core | `test_digest_provenance` | Legacy digest of other bytes, such as JSON with spaces | Conversion refused; re-derived |
| 77 | None | Not adopted: no historical identifiers | Legacy `c-` with 16 hex digits | Content or a scoped crosswalk entry required |
| 78 | None | Not adopted: no historical identifiers | One legacy value in two scopes | Two scoped entries |
| 79 | Family | `tests/taxonomy/test_decisions.py`: a changed concept key re-keys its mapping | Key that embeds a changed key | Whole dependency chain re-derived |
| 80 | None | Not adopted: no historical dependencies | Missing or purged dependency | Status `unrecoverable`; no new key fabricated |
| 81 | KN | Import a foreign claim with no binding | Foreign legacy identifier without a crosswalk | Kept as typed legacy provenance |
| 82 | Family | `tests/taxonomy/test_decisions.py`: the saved verdict misses the changed mapping | Review target content changed | Review stale; no inherited approval |
| 83 | Family | `tests/profiles/test_review.py`: tied events follow predecessors; forks conflict | Historical outcome that depended on key order | Preserved by recorded order or binding, or an unresolved conflict |
| 84 | Ties | Repeat tolerance grouping with permuted keys | Values `0, 1, 2` with tolerance 1 | Grouping invariant under key substitution |
| 85 | KN | Verify journal and rebuild twice with shuffled rows | Journal bytes | Unchanged, verified before and after |
| 86 | KN | Verify journal and rebuild twice with shuffled rows | Restore in another row order | Same records and history |
| 87 | Clock | Mint at the clock boundary and compare persisted UUIDs | UUIDv7 minted twice in one millisecond | Distinct identifiers |
| 88 | Clock | Mint at the clock boundary and compare persisted UUIDs | Clock moved backwards, or a late observation | No reuse; no ordering assumption |
| 89 | Clock | Mint at the clock boundary and compare persisted UUIDs | Pre-1970 instant for UUIDv7 | Refused |
| 90 | Clock | Mint at the clock boundary and compare persisted UUIDs | UUIDv7 values spanning timestamp bit 47 | Unsigned order stays correct |
| 91 | KN | Resolve two replicas against the authority | Same anchor on two hosts | One identity from the minting authority |
| 92 | KN | Resolve two replicas against the authority | Merge, split, redirect chain, cycle, retired object | Keys unchanged; resolution explicit, loop-free, never arbitrary |
| 93 | KN | Validate occurrence graph before advancing head | History A, B, A | Two revisions, three occurrences |
| 94 | KN | Validate occurrence graph before advancing head | Unchanged head published again | No new occurrence |
| 95 | KN | Validate occurrence graph before advancing head | Two successors of one occurrence | Refused |
| 96 | KN | Validate occurrence graph before advancing head | Predecessor from another entity or history | Refused |
| 97 | KN | Validate occurrence graph before advancing head | Build without prior history for an existing history | Refused; never a silent reset |
| 98 | KN | Restore, suppress and republish the capture | Same content captured under a new fetch | Keys follow the full recipe; suppression follows scope |
| 99 | KN | Restore, suppress and republish the capture | Purged content arriving again | Ineligible until a policy decision |
| 100 | KN | Restore, suppress and republish the capture | Restricted record in an unrestricted export | Neither record, key, nor crosswalk entry exported |
| 101 | Core | `test_bad_codec` | Each version or variant bit flipped | Refused, including by generated SQL checks |
| 102 | Contract | Insert into generated nullable UUID column | Optional PostgreSQL key holding NULL | Accepted |
| 103 | Contract | Insert into generated nullable UUID column | Optional PostgreSQL key holding a non-RFC variant | Refused |
| 104 | Core | `test_signed_halves_all_codes` | Java `UUID.compareTo` on valid keys through kind `0x7FF` | Same order as bytes |
| 105 | Core | `test_refusals` | Kind code `0x800` or above | Refused (`registry.code_range`) |
| 106 | KN | Repeat lake scan with and without pruning after rewrite | Iceberg bounds over a column of foreign UUIDs | No wrong pruning; such columns are `fixed[16]` |
| 107 | KN | Repeat lake scan with and without pruning after rewrite | Trino, Spark, DuckDB, and PostgreSQL round trips | All 16 bytes and the order kept |
| 108 | KN | Repeat lake scan with and without pruning after rewrite | Iceberg bucket | Iceberg's Murmur3 vectors reproduce |
| 109 | KN | Repeat lake scan with and without pruning after rewrite | Bloom filters on and off | Same results |
| 110 | KN | Repeat lake scan with and without pruning after rewrite | Compaction, rewrite, or partition evolution | Same keys and reference closure |
| 111 | Core | `test_bad_codec` | Upper-case label or digit, whitespace, final newline, braces, URN, bare UUID, display prefix | Refused by the key parser |
| 112 | Core | `test_bad_codec` | Label of another kind on valid digits | Refused |
| 113 | Core | `test_references` | Key of the right shape in a field of another kind | Refused |
| 114 | Book | Round-trip package members and compare bytes | Current keyed file name | Read by the file-name adapter |
| 115 | Core | `test_bad_codec` | Legacy `.md` identifier where a key is expected | Refused; only the legacy adapter reads it |
| 116 | Book | Round-trip package members and compare bytes | Two members differing only by case | Refused before writing or extracting |
| 117 | Book | Round-trip package members and compare bytes | CRLF versus LF in a keyed artifact | Written as LF bytes, so revisions stay stable |
| 118 | Core | `test_archive_identity` | Another UUID version, variant, prefix, or letter case where an archive identity is declared | Refused (`type.union`) |
