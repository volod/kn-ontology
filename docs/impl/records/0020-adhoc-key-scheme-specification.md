# Key Scheme Specification

## Work contract

Direct request (2026-12-20) from the owner, as part of a study across KN Event Horizon,
book-ocr, and kn-ontology. SHA-256 values serve as keys, references, and integrity digests across
the system. Identifier size affects more than bytes: it decides how well database indexes work and
how clearly a cross-reference can be checked. kn-ontology is the core of the whole system, so the
refactoring starts here, giving KN one integral scheme. Update the kn-ontology and book-ocr
specifications so these two repositories are refactored first.

The measurements and the comparison with serial numbers are in KN Event Horizon's
`docs/impl/records/0124-adhoc-compact-key-study.md`. This record covers the kn-ontology part.
It changes the specification and plan only.

## Implementation and decisions

Inventory of identifiers in `src/kn_ontology/` at `v2.0.0`, excluding `devtools/`:

| Identifier | Form | Derivation |
| --- | --- | --- |
| Concept, relationship, proposal | `c-`, `r-`, `q-` plus 16 hex digits | SHA-256 of NUL-joined strings, truncated to 64 bits (`ontology/terms.py`) |
| Taxonomy mapping | `m-` plus 64 hex digits | SHA-256 of `json.dumps(sort_keys=True)`, with the float score inside (`taxonomy/match.py`) |
| Graph entity | `entity:` plus 64 hex digits | SHA-256 of `json.dumps` without sorted keys (`graph/terms.py`) |
| Lexicon flag | `lex-` plus 64 hex digits | SHA-256 of NUL-joined fields (`lexicon/evidence.py`) |
| Corpus reference hub | `reference-` plus 64 hex digits | SHA-256 of pydantic `model_dump_json` (`corpus/graph.py`) |
| Revision, snapshot, evidence reference, statement, identity, decision, conflict | `rev-`, `snap-`, `ref-`, `st-`, `idn-`, `dec-`, `cf-` plus 64 hex digits | `canonical_digest`: compact, key-sorted, ASCII JSON (`contracts/snapshot.py`) |
| Artifact, scheme and source checksums | 64 hex digits | SHA-256 of exact bytes: integrity digests |

Only `TARGET_PATTERN` in `contracts/statement_set.py` checks a referenced kind (`st-` or `idn-`).
KN Event Horizon's `canonical()` writes the same bytes as `canonical_digest`, so both can share
one key input encoding.

First decisions, before the audit. The [audit](#audit-and-second-opinion) refined them:
two-stage derivation, layout T, roles, recipes, and migration modes.

- Roles: integrity digest, content key, opaque identifier, and logical, positional, or
  producer-native identifier. The audit added operation key, archive identity, version digest, and
  hash link.
- A content key is a 128-bit UUIDv8 holding a 12-bit kind code and hash bits. The text form is
  `<label>-<32 hex>`, and the key can be stored as a native 16-byte UUID. The kind code makes every
  key show its kind in any storage, so a reference can be checked without a join, and the text label
  keeps the existing prefixes readable.
- The first draft kept the kind out of the hash. The audit binds it through the two-stage
  derivation, which still converts a stored identity digest `D` without the input when `D` covers
  exactly the new canonical bytes. A key input names another record by its key's text form. When an
  embedded key changes form, the input changes too, so those records are re-derived from content.
- A kind registry with allocated ranges: kn-ontology `0x001` to `0x0FF`, book-ocr `0x100` to
  `0x1FF`, KN Event Horizon `0x200` to `0x3FF`. `0x000` and `0x800` and above are never assigned.
- Major release `3.0.0`. Anchors and label-derived note names keep their form. Entity notes in the
  `ontomark` and `open-ontologies` profiles are named by the entity digest (`vault/profiles.py`), so
  they take the new key's digits, and the release notes list them.

Rejected: database serial numbers as identifiers, because they depend on insertion order and
break replay and cross-repository references. Also rejected: 64-bit deterministic keys, because of
collision risk at corpus scale, and a key without a kind code, which cannot show its kind in a bare
UUID column. The KN record gives the measurements.

## Audit and second opinion

On 2026-12-20 the owner asked for an audit against big-data practice, precise specifications in all
three repositories, and a second opinion from the Codex `gpt-6.3-astra` model. The audit took new
measurements: random hash keys insert 3.3 to 10 times slower than time-ordered keys into a
PostgreSQL B-tree, with a 28 percent larger index. Day-bucketed keys arriving by day recover most of
that speed. In Parquet, a key lookup reads 32 of 32 row groups with random keys and 1.5 with
day-bucketed keys. KN Event Horizon's record 0124 holds the numbers, the Codex briefs and results,
and a disposition for every Codex finding.

The audit changed the specification here:

- The normative [identifier specification](../../design/identifiers.md) now holds the detail. The
  specification section states the promise, the release gates, and the evaluation.
- Two-stage derivation `H = SHA-256("kn-key/v1" || 0x00 || uint16_be(kind) || D)`, following
  Codex's D3 recommendation. The author's bit packing reproduced Codex's independent vector exactly.
- Layout T: a 16-bit Unix day after the kind code, only for append-heavy kinds whose recipe already
  holds a fixed UTC creation time. Codex preferred uniform keys (D5). The measurements decided for
  layout T, limited so that no time is ever added to a recipe.
- Kind codes are limited to `0x001`-`0x7FF`, so signed and unsigned comparisons agree.
- Explicit identity recipes of stable field IDs, with registered normalizers, including
  `concept_label_v1` for the released concept-key normalization.
- A closed canonical profile, with exact decimals and refusal of floats, nulls, lone surrogates,
  and NUL.
- One conflict rule at every boundary. Codex found writers in `ontology/book.py`,
  `contracts/statements.py`, `profiles/review.py`, and `maps/graph.py` that merge or overwrite by
  ID.
- Keys never decide meaning. `profiles/review.py` orders decisions by timestamp and decision ID.
- Content revisions and their occurrences are separate identities.
- A narrowed citation rule: snapshot identity includes the citation by design, and the logical
  identities exclude it.
- Typed fields for concept label and sense, so `alpha#1` cannot meet sense 1 of `alpha`.
- An inventory gate covering passages, maps, coverage findings, graph reference nodes, and
  diagnostic payloads.
- Migration modes, scoped crosswalks with statuses, verified review bindings, and a migration tool
  in place of a universal crosswalk.
- Storage profiles, release gates G1 to G10, about 90 corner cases, and seven example vectors.

A second Codex pass reviewed the final text. It recomputed every vector independently, with no
mismatch, and kept layout T after weighing the measurements. It found these remaining defects, and
each one changed the [identifier specification](../../design/identifiers.md):

- `U+007F` was specified as literal, but Python escapes it.
- Layout T could not be derived from `D` alone.
- `concept_label_v1` was incomplete; its exact steps are now checked against `ontology/terms.py`.
- Unicode stability was overstated; normalizers now pin their tables.
- KN's dotted field IDs did not fit the canonical member grammar.
- Kind-level acyclicity forbade predecessor chains.
- Positional senses could inherit another meaning.
- Publication histories lacked a name and validation rules.
- Types could alias.
- Registry pinning and extensions did not compose. Registry snapshots now use a verified compatible
  superset.
- The last-day partition bound wrapped around.
- Several storage, migration, and wording issues remained.

KN Event Horizon record 0124 lists every finding with its change. The plan gained two
requirements: a transitional allowance for inventoried `2.x` derivations until
`key-scheme-families`, and the `3.0.0` compatibility baseline prepared in the same change as the
schema changes.

## Acceptance evidence

Accepted as a specification change. `make lint-spec-plan` reports no findings. The plan has three
agent tasks under `key-scheme`.

## Handoff

The plan went from 0 to 3 tasks (3 agent, 0 human): `key-scheme-core`, `key-scheme-families` and
`key-scheme-release`. The audit rewrote their scopes and kept the count. The new capability
`key-scheme` is `planned`. book-ocr adopts the release under its `shared-key-scheme` capability. KN
Event Horizon adopts it in its `compact-keys` group.
