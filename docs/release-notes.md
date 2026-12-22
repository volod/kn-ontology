# Release Notes

Each release names its Git tag, distribution version, and the record families it supports. Install
a release by pinning its tag in the Git URL shown in the [README](../README.md#install-and-try).

## 3.1.0

Git tag `v3.1.0`, distribution `3.1.0`. Requires Python 3.12 or newer. The runtime dependencies are
unchanged: pydantic, PyYAML, and rdflib.

A producer that registers its own kinds can now build schema patterns for them and declare archive
identifiers in its recipes. Every key, record schema, and registry digest of `3.0.0` is unchanged,
so no record is regenerated.

### New interfaces

- **Patterns for producer kinds.** `keys.key_pattern` takes a producer's merged registry:
  `key_pattern("bdoc", registry=REGISTRY)`. It accepts producer and core labels together. Without
  `registry` it covers the core kinds, as before.
  [Content keys](impl/current/product-core.md#content-keys).
- **Archive identities.** The recipe type `Value(type="archive", prefix="urn:uuid:")` accepts the
  UUIDv5 that an archive format froze. It requires the declared prefix, the RFC variant, and
  lowercase hyphenated text, and refuses anything else as `type.union`. The `opaque` type still
  accepts only UUIDv7. No kn-ontology kind uses the new type.

### Schema versions

`kn-ontology.key-registry` gains version `1.1.0`, which adds the `archive` recipe type. Version
`1.0.0` and every other published schema keep their bytes.

A registry declares the lowest version that holds its recipe types, and `Registry.extend` sets it.
A registry with an `archive` type is `1.1.0`. Every other registry stays `1.0.0` with the same
bytes and digest, including `CORE`, whose digest is still
`7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff`.

### Behavior to check

- `3.0.0` refuses a `1.1.0` registry snapshot. Upgrade every reader before a producer publishes one.
- `EXTENSION_FAMILIES` holds two entries with the schema ID `kn-ontology.key-registry`. Select an
  extension by schema ID and version, not by schema ID alone.
- `key_pattern` refuses an unregistered label with `KeyErrorDetail`, a `ValueError`, whose category
  is `registry.unknown_kind`. `3.0.0` raised `KeyError`.

### Documentation

The [identifier specification](design/identifiers.md#migration) no longer promises a migration
tool or a crosswalk format. kn-ontology ships neither, as `3.0.0` already stated. A producer that
keeps historical records owns their migration.

### Upgrading from 3.0.0

Change the pin to `v3.1.0`. Move book-ocr's pin first, because KN Event Horizon and loc-lm-bench
resolve kn-ontology through it. book-ocr can then replace its own `key_pattern` with the shared
one, and KN Event Horizon can declare archive fetch references with the `archive` type.

## 3.0.0

Git tag `v3.0.0`, distribution `3.0.0`. Requires Python 3.12 or newer. The runtime dependencies are
unchanged: pydantic, PyYAML, and rdflib. The wheel also ships the pinned Unicode 15.0 tables
`kn_ontology/keys/unicode15.json`.

Every record identifier is now a typed content key of one scheme, defined in the
[identifier specification](design/identifiers.md). A key is a 16-byte RFC 9562 version 8 UUID
whose first 12 bits name its kind, written as `<label>-<32 lowercase hex>`. It is derived from
the canonical bytes of an explicit recipe of typed fields, so a reader can check which kind of
record a reference names, and re-derive and verify the key. [Content keys](impl/current/product-core.md#content-keys)
describes the interface.

### Breaking changes

- **No migration.** This release ships no migration tool, crosswalk, or reader of earlier
  records. Records of `2.0.0` and `0.1.0` are regenerated from their sources. A `2.x` record does
  not validate against a `3.0.0` schema.
- **Saved reviews.** Taxonomy verdicts are stored by mapping key, so a `2.x` decision store matches
  no `3.0.0` mapping and its mappings are reviewed again. Statement decisions now name their
  causal predecessor in `previous`, and a `2.x` decision log is recorded again.
- **Baseline.** The `v2.0.0` compatibility baseline is retired. The new release baseline,
  `tests/compatibility/release-v3.0.0.json`, pins the 3.0.0 public surface, the default and
  extension catalogs, every schema, and the planted outputs. Releases within 3.x keep them.
- **Conflicts.** Every boundary that builds or deduplicates keyed rows refuses one key with
  different identifying content as `identity.conflict`. The book's concepts, proposals and
  relationships, graph reference nodes, corpus hubs, anchor outcomes, statement evidence,
  knowledge-map nodes and edges, decision logs, and passage catalogs merged or overwrote such
  rows before.
- **Order.** No decision, winner, group, or order depends on a key value. Statement review walks
  one decision chain and raises `profiles.review.ReviewOrderError` for a fork, a missing
  predecessor, or several roots. `save_statement_decision` refuses a decision recorded against an
  older head. Map neighborhoods and reviewed retrieval expansion rank by node kind, label and
  logical record ID, and by passage source and ordinal, rather than by key.
- **Vault names.** Note names never differ only by case. `vault.profiles.apply_profile` refuses
  two paths that one case-insensitive filesystem would merge, and validation reports them.

Removed and changed Python names:

| `2.0.0` | `3.0.0` |
| --- | --- |
| `ontology.terms.concept_id`, `relationship_id`, `proposal_id` | `contracts.ontology.concept_identity`, `relationship_identity`, `proposal_identity`, which return a `keys.Identity` whose `text` is the key |
| `graph.terms.graph_id` | `contracts.graph.entity_identity` and `reference_identity` |
| `contracts.snapshot.canonical_digest` | `keys.issue` for a key, `keys.version_digest` for a version digest |
| `anchors.payload_reference_id`, `profiles.validate.payload_target`, `PAYLOAD_PREFIX` | `contracts.anchors.payload_id` |
| The `REFERENCE_`, `REVISION_`, `SNAPSHOT_`, `STATEMENT_`, `IDENTITY_`, `DECISION_` and `CONFLICT_PREFIX` constants | The kind label, and `keys.key_pattern(label)` for its schema pattern |
| Each `*_ID_PATTERN` accepted a prefix and hex digits | Each pattern accepts only keys of its kind code |
| - | Required `Concept.sense_sha256`, `OntologyProposal.block`, `TaxonomyMapping.support_sha256` and `MappingFields.support_sha256`; `ontology.book.Draft` takes `sense_sha256` after `sense` |

### Identifiers

Each identifier family and its `3.0.0` kind. Every kind uses layout P, and its recipe lists the
canonical members that identify it.

| Record family | Field | `2.0.0` form | `3.0.0` kind | Identifying members |
| --- | --- | --- | --- | --- |
| `ontology` | `Concept.concept_id`, knowledge-graph concept nodes | `c-` and 16 hex digits | `c` (`0x001`) | Source checksum, printed label, and the digest of the sense's own definition |
| `ontology` | `Relationship.relationship_id` | `r-` and 16 hex digits | `r` (`0x002`) for a directed kind, `related` (`0x003`) for `related` | Source, kind, subject and object; or source and the set of two ends |
| `ontology` | `OntologyProposal.proposal_id` | `q-` and 16 hex digits | `q` (`0x004`) | Source, the claim's fields, and its printed block |
| `taxonomy-mappings` | `TaxonomyMapping.mapping_id` | `m-` and 64 hex digits of the whole record, score included | `m` (`0x005`) | Concept, pinned scheme edition, reference, mapping kind, method, and a digest of the supporting text; never the score |
| `knowledge-graph` | `EntityNode.node_id` | `entity:` and 64 hex digits | `entity` (`0x006`) | Source, term type, label, and printed definition |
| `knowledge-graph` | Reference `ConceptNode.node_id` | `reference:` and 64 hex digits | `refc` (`0x007`) | Scheme ID and the scheme's concept identifier |
| Lexicon flags | `entry_id` | `lex-` and 64 hex digits | `lex` (`0x008`) | Source, reason, observed and expected text, and evidence |
| `corpus-graph` | `hub_id` of a reference hub | `reference-` and 64 hex digits | `hub` (`0x009`) | Pinned scheme edition and reference |
| `source-snapshot` | `revision_id` | `rev-` and 64 hex digits | `rev` (`0x00A`) | Source ID and content digest |
| `source-snapshot` | `snapshot_id` | `snap-` and 64 hex digits | `snap` (`0x00B`) | Collection, base snapshot, and a version digest of the rest of the manifest |
| `evidence-anchors` | `reference_id` | `ref-` and 64 hex digits | `ref` (`0x00C`) | Source, revision, artifact path and digest, and selector |
| `statements` | `statement_id` | `st-` and 64 hex digits | `st` (`0x00D`) | Profile, subject, property, value, qualifiers, times, evidence, and provenance |
| `statements` | `identity_id` | `idn-` and 64 hex digits | `idn` (`0x00E`) | Label, basis, the members proposed as one identity, and any reference |
| `statements` | `decision_id` | `dec-` and 64 hex digits | `dec` (`0x00F`) | Target, verdict, reviewer, reason, decision time, and the predecessor in `previous` |
| `statements` | `conflict_id` | `cf-` and 64 hex digits | `cf` (`0x010`) | The two conflicting statements |
| `passage-catalog` | `passage_id` | `pass-` and 64 hex digits | `pass` (`0x011`) | Source ID, document ID, and the producer's passage key |
| `passage-catalog` | `passage_revision_id` | `prev-` and 64 hex digits | `prev` (`0x012`) | Passage and the SHA-256 of its text |
| `knowledge-map` | `node_id` | `node-` and 64 hex digits | `node` (`0x013`) | Node role and the ordered identifiers it projects |
| `knowledge-map` | `edge_id` | `edge-` and 64 hex digits | `edge` (`0x014`) | The link, or the statement it projects |
| `coverage-report`, `coverage-review` | `finding_id` | `cov-` and 64 hex digits | `cov` (`0x015`) | Snapshot, expectation, and digests of the evaluated basis and the finding |

These keep their form: anchors and evidence locators, label-derived note names, logical source
IDs, artifact, scheme and source checksums, and the `review-<slug>` corpus hubs. A diagnostic
payload that is no valid record keeps a producer-native `payload-` identifier with the version
digest of its JSON. Page and structure graph nodes, producer passage keys, and reference scheme
concept IDs stay producer-native. A source citation never enters a key.

### Schema versions

Every family whose records carry keys moved to major version `2.0.0`, and its `1.0.0` schema file
is removed. Families with no key kept `1.0.0` with unchanged bytes.

| Family | `2.0.0` release | `3.0.0` release |
| --- | --- | --- |
| `kn-ontology.ontology` | `1.0.0` | `2.0.0` |
| `kn-ontology.taxonomy-mappings` | `1.0.0` | `2.0.0` |
| `kn-ontology.knowledge-graph` | `1.0.0` | `2.0.0` |
| `kn-ontology.corpus-graph` | `1.0.0` | `2.0.0` |
| `kn-ontology.term-candidates` | `1.0.0` | `1.0.0` |
| `kn-ontology.source-snapshot` | `1.0.0` | `2.0.0` |
| `kn-ontology.evidence-anchors` | `1.0.0` | `2.0.0` |
| `kn-ontology.domain-profile` | `1.0.0` | `1.0.0` |
| `kn-ontology.statements` | `1.0.0` | `2.0.0` |
| `kn-ontology.passage-catalog` | `1.0.0` | `2.0.0` |
| `kn-ontology.knowledge-map` | `1.0.0` | `2.0.0` |
| `kn-ontology.coverage-profile` | `1.0.0` | `1.0.0` |
| `kn-ontology.coverage-report` | `1.0.0` | `2.0.0` |
| `kn-ontology.coverage-review` | `1.0.0` | `2.0.0` |
| `kn-ontology.key-registry` | - | `1.0.0`, new extension |

`FAMILIES` keeps its five members in the same order, and `EXTENSION_FAMILIES` appends the key
registry after the original nine.

### Codecs

- **Text.** `<label>-<32 lowercase hex>`, matched in full. `KeySpace.to_text` and `to_bytes`
  convert between it and the 16-byte form, and `KeySpace.kind` reads the kind from either.
- **IRIs.** Concept and entity IRIs in the SKOS Turtle are the namespace and the key's text form,
  `urn:book-ocr:ontology:<key>`. They were `urn:book-ocr:ontology:<source sha256>:<id>`. Scheme,
  class and property IRIs stay specific to the source.
- **Note names.** Entity notes are named `ontology/entities/<entity key>.md`. Concept, scheme,
  reference and taxonomy notes keep their label-derived names, and `keys.name_digest` keeps the
  digests in taxonomy note names.

### Renamed entity notes

Only the `open-ontologies` and `ontomark` profiles write entity notes. Each moves from
`ontology/entities/<64 hex digits>.md` to `ontology/entities/<entity key>.md`. The planted
compatibility sources print no typed entity, so no note in the release baseline is renamed, and
every other vault path and validator finding equals `2.0.0`. The vault test fixture renames its one
entity note:

| Entity | `2.0.0` note | `3.0.0` note |
| --- | --- | --- |
| DPI | `ontology/entities/d401ce62841c2c8e14b18c4f662613b31903e76517a614c5247224ab15ade15f.md` | `ontology/entities/entity-00608ce3d46b870d8f82fbda0ed6eaa0.md` |

### Registry and vectors

`kn_ontology.keys.CORE` is the registry snapshot of all 21 kn-ontology allocations, codes
`0x001` to `0x015`. No producer extension is registered in this release, so it is also the merged
snapshot. Its canonical serialization `CORE.canonical()` has the SHA-256 digest
`7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff`. Artifacts pin that digest,
and a producer combines its kinds with `CORE.extend`.

Each kind has one reviewed positive vector, whose input is in `CORE.kinds[i].positive`, and one
negative vector that is refused as `absence.required` at the `Input` stage. Building a `KeySpace`
replays all 42, and an independent implementation in the test suite reproduces them.

| Code | Kind | Positive vector key |
| --- | --- | --- |
| `0x001` | `c` | `c-0017d8bcaf008c89bc3c23e49219a61d` |
| `0x002` | `r` | `r-002ac23e69498ecc8a57c53079ecc6d2` |
| `0x003` | `related` | `related-0033e061fbf28ff89f832433da3d83fc` |
| `0x004` | `q` | `q-00465ce54f0f869bab87c18358abc2d4` |
| `0x005` | `m` | `m-005bc9ab43318776a50da1ad7f11103d` |
| `0x006` | `entity` | `entity-0068ddf4c25e816692a5b078c80e3b03` |
| `0x007` | `refc` | `refc-007b121bec9080c9b15242975b9e969c` |
| `0x008` | `lex` | `lex-008625bc10c984d483f4ee5a650ddcb7` |
| `0x009` | `hub` | `hub-009a848d905e85a9a8c22b951244085c` |
| `0x00A` | `rev` | `rev-00a913118be38d768c9619938978bae4` |
| `0x00B` | `snap` | `snap-00b857ec13d784c08cf16fc50ad28a83` |
| `0x00C` | `ref` | `ref-00cc932342588c2c8250084cbbdb3671` |
| `0x00D` | `st` | `st-00d90768acb182c48748c19a8a61e2e3` |
| `0x00E` | `idn` | `idn-00e6c210a89f8b2e81e28dcfa61bc198` |
| `0x00F` | `dec` | `dec-00f3759040a18d91bd2cdfbca2913333` |
| `0x010` | `cf` | `cf-010b7d9bea568ab7b4429d0056210e25` |
| `0x011` | `pass` | `pass-011973cb1167829db6f1fc7ebd0630d8` |
| `0x012` | `prev` | `prev-0122687195d88e91ac636f4abe0864bb` |
| `0x013` | `node` | `node-013b5d9780c38d9f90f5bb79c68946ec` |
| `0x014` | `edge` | `edge-014bf353a00d80159be4118e51851440` |
| `0x015` | `cov` | `cov-0152694abf1a8d60a6faa707adfe8afb` |

### New interfaces

- **Key module.** `kn_ontology.keys` derives a key from typed fields, canonical bytes, or a
  retained identity digest, checks typed and scoped references and instance dependencies, and
  reconciles batches under the conflict rule. `keys.Ledger` and `keys.admit` guard a dictionary
  or deduplication boundary. [Content keys](impl/current/product-core.md#content-keys).
- **Key registry.** `contracts.key_registry.Registry` holds kinds, recipes, normalizers, vectors
  and range allocations, verifies producer extensions against every historical allocation, and
  has a digest. Its schema is the `kn-ontology.key-registry` extension.
  [Allocation history](impl/current/product-core.md#allocation-history-and-verification).
- **Review chain.** `profiles.review.DecisionLog` records one decision chain, `log_head` names its
  head, and `decision_order` replays it.

### Upgrading from 2.0.0

Regenerate every record, vault, and Turtle export from its sources with `3.0.0`, and review the
mappings and statements again. Move book-ocr's pin to `v3.0.0` first: KN Event Horizon and
loc-lm-bench resolve kn-ontology through book-ocr, and an application that imports the key module
in the same environment needs the same ref. book-ocr adopts the keys under its
`shared-key-scheme` capability and KN Event Horizon in its `compact-keys` group.

## 2.0.0

Git tag `v2.0.0`, distribution `2.0.0`. Requires Python 3.12 or newer. The runtime dependencies are
unchanged: pydantic, PyYAML, and rdflib.

### Breaking changes

- `kn_ontology.contracts.KN_ONTOLOGY_VERSION` is removed. Read the installed version from
  `kn_ontology.project_info().version`.
- The `v1.0.0` compatibility baseline is retired, so later releases no longer promise `0.1.0`
  behavior. The new release baseline, `tests/compatibility/release-v2.0.0.json`, pinned the 2.0.0
  public surface, the default and extension catalogs, every schema, and the planted outputs.
  Releases within 2.x keep them.

### Upgrading from 0.1.0

Checked against the retired `v1.0.0` baseline, the only difference is the removed version
constant. Every other import, the ordered five-family `FAMILIES` binding, the default
`schema_exports()` selection, the bytes of the five `1.0.0` schemas, concept IDs, locators, and
rendered outputs are unchanged. book-ocr uses none of the removed names. Move its pin to
`v2.0.0` first: KN Event Horizon and loc-lm-bench resolve kn-ontology through book-ocr, and an
application that imports the new APIs in the same environment needs the same ref. New records are
opt-in through `EXTENSION_FAMILIES`, for example `schema_exports(FAMILIES + EXTENSION_FAMILIES)`.

### Record families

All nine extension families are version `1.0.0`, with schemas committed under `schemas/`.

| Family | Holds |
| --- | --- |
| `kn-ontology.source-snapshot` | Immutable source revisions, artifact digests, provenance, and changes |
| `kn-ontology.evidence-anchors` | Admitted evidence that text, media, and record references resolved to |
| `kn-ontology.domain-profile` | A producer's object, property, and qualifier types and constraints |
| `kn-ontology.statements` | Typed, qualified statements with evidence, review, identities, and conflicts |
| `kn-ontology.passage-catalog` | Admitted passages with original text, aliases, and evidence references |
| `kn-ontology.knowledge-map` | Scoped graph projections with evidence links, facet counts, and review history |
| `kn-ontology.coverage-profile` | Scoped coverage expectations |
| `kn-ontology.coverage-report` | Evidence and findings of one coverage evaluation |
| `kn-ontology.coverage-review` | An adjudication pinned to the original coverage finding |

### New interfaces

- **Source citations.** Views, SKOS Turtle, corpus publications, and vault validation accept an
  optional one-line source citation. Leaving it out renders every output as before.
  [Source citations](impl/current/product-core.md#source-citations).
- **Source snapshots.** `snapshot.build` records replayable source revisions and their changes.
  `snapshot.publish.LocalSnapshotPublisher` stores them by digest.
  [Source snapshots](impl/current/source-snapshots.md).
- **Evidence anchors.** `anchors.resolve.EvidenceResolver` opens a text span, a media interval, or a
  record field of a recorded revision, or returns a diagnostic.
  `anchors.selectors.json_records` and `json_lines_records` read keyed producer records.
  [Evidence anchors](impl/current/evidence-anchors.md).
- **Domain profiles and statements.** `profiles` validates typed, qualified statements against a
  versioned profile and applies review decisions, identities, and conflicts.
  [Domain profiles](impl/current/domain-profiles.md).
- **Passage index.** `passages.build` builds a scoped passage catalog and `passages.search` searches
  it lexically. Each hit opens its exact source span.
  [Passage index](impl/current/passage-index.md).
- **Knowledge maps.** `maps` projects topic, source, cross-source, and review views with facets
  and an opt-in reviewed passage expansion. [Knowledge maps](impl/current/knowledge-maps.md).
- **Coverage.** `coverage` checks scoped evidence against declared expectations and keeps curator
  decisions across snapshots. [Coverage profiles](impl/current/coverage-profiles.md).

`kn_ontology.testing` gains synthetic fixtures for each interface.

### Producer pilots and tooling

Repository runs replay offline fixtures for Ramble Session, Nadra, ss-video, fl-op, and arxiv-int.
They exercise the interfaces end to end and stay outside the consumer API. The
[development guide](guide/development.md#installed-library) lists every run. Each run writes to
`$DATA_DIR/<method>/<run-id>/` and exits nonzero when a check fails. `make help` groups the
targets by section, and `make capture-release REF=<tag>` and `make capture-release-candidate`
capture compatibility baselines.

## 0.1.0

Git tag `v1.0.0`, distribution `0.1.0`. The initial standalone library: evidence-grounded
ontology assembly and typed candidates, checksum-pinned SKOS and CSV scheme interchange,
evidence-scoped mapping review, the evidenced knowledge graph, cross-source grouping, Markdown and
Obsidian views in four profiles, and the lexicon cross-check. It publishes five record families at
version `1.0.0`: ontology, term candidates, taxonomy mappings, knowledge graph, and corpus graph.
