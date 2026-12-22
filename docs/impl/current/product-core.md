# Library interface

Install the `kn-ontology` distribution and import `kn_ontology`. The wheel ships `py.typed`,
the record models, and synthetic fixtures. `project_info()` reports the installed identity.
The [README](../../../README.md#install-and-try) shows a Git install and a Python example.

The [release notes](../../release-notes.md) list each Git ref, its distribution version, and
the record families it supports.

## Evidence and contracts

Provide the `EvidenceSource` protocol in [port.py](../../../src/kn_ontology/port.py). Each
`SourceDoc` identifies its text, role, fragments, and unresolved ranges. An evidence span is
half-open and can carry a page locator, a note locator, or both. Supply glossary or index
`Claims` from your document parser. Use `ontology.assemble.assemble_ontology(source, claims)`
for evidence-backed concepts and relationship proposals and `candidates.extract.collect_candidates`
for typed candidate terms.

When a producer repeats a glossary claim with the same definition, references to either claim
object resolve to the same sense. Index headings that use an unambiguous glossary alias attach
to that sense.

`kn_ontology.testing` includes two in-memory Markdown sources with a shared concept, optional
examples of locators and uncertainty, and a pinned synthetic SKOS scheme. It also exposes
`MemoryEvidenceSource.from_documents` and `markdown_document` for consumer tests.

`contracts.catalog.FAMILIES` describes the ontology, term candidates, taxonomy mappings,
knowledge graph, and corpus graph. `schema_exports()` returns files by relative path with
canonical bytes. book-ocr imports `FAMILIES` when building its contract catalog. The committed
schemas cover [ontology](../../../schemas/kn-ontology.ontology/2.0.0.schema.json),
[term candidates](../../../schemas/kn-ontology.term-candidates/1.0.0.schema.json),
[taxonomy mappings](../../../schemas/kn-ontology.taxonomy-mappings/2.0.0.schema.json),
[knowledge graph](../../../schemas/kn-ontology.knowledge-graph/2.0.0.schema.json),
and [corpus graph](../../../schemas/kn-ontology.corpus-graph/2.0.0.schema.json).

### Content keys

Every record family issues its identifiers through
[kn_ontology.keys](../../../src/kn_ontology/keys/__init__.py) under the
[identifier scheme](../../design/identifiers.md). The
[registry schema](../../../schemas/kn-ontology.key-registry/1.0.0.schema.json) holds the
allocations. A key is `<label>-<32 hex>`: a 16-byte RFC 9562 version 8 UUID whose first three
digits are the kind code. Every recipe uses layout P, and each record keeps the identifying fields
its recipe names, so its validator re-derives every key it holds and refuses a mismatch.

| Code | Label | Record | Identified by |
| ---: | --- | --- | --- |
| 1 | `c` | Concept | Source checksum, printed label (`concept_label_v1`), `sense_sha256` |
| 2, 3 | `r`, `related` | Relationship | Source, kind, subject and object; `related` takes the set of two ends |
| 4 | `q` | Ontology proposal | Source, kind, reason, method, label, relation, endpoint labels, `block` |
| 5 | `m` | Taxonomy mapping | Concept, pinned scheme edition, reference, kind, method, `support_sha256` |
| 6 | `entity` | Graph entity | Source, term type, label, printed definition |
| 7 | `refc` | Graph reference concept | Scheme ID and the scheme's concept identifier |
| 8 | `lex` | Lexicon flag | Source, reason, observed and expected text, page, context, mapping, evidence |
| 9 | `hub` | Corpus reference hub | Pinned scheme edition and reference |
| 10, 11 | `rev`, `snap` | Source revision, snapshot | Source and content digest; collection, base and manifest digest |
| 12 | `ref` | Evidence reference | Source, revision, artifact and digest, typed selector |
| 13 to 16 | `st`, `idn`, `dec`, `cf` | Statement, identity, decision, conflict | Their statement-family fields; `dec` includes `previous` |
| 17, 18 | `pass`, `prev` | Passage, passage revision | Source, document and passage key; passage and text digest |
| 19, 20 | `node`, `edge` | Map node and edge | Role and logical parts; relation and ends, or one statement |
| 21 | `cov` | Coverage finding | Snapshot, expectation, basis and finding digests |

A concept's sense digest is the version digest of its printed definition with whitespace
collapsed (`ontology.terms.sense_digest`). `sense` and `key` only number senses for display, so a
definition printed before an existing one never moves that sense's key, and a label `alpha#1`
never meets sense 1 of `alpha`. A mapping's support digest covers both labels, the matched forms
and contexts, and each evidence block's exact text; its float `score` never identifies it. A saved
mapping verdict therefore applies only to the exact supporting text it was given for.

```python
from kn_ontology.keys import KEYS, check_key, identify, issue

fields = {"source_id": "example:pulse", "content": "1" * 64}
key = issue("rev", fields)
assert KEYS.kind(key).label == "rev" and identify("rev", fields).text == key
check_key("rev", key, fields)
```

`issue(label, fields)` returns a key and `identify` its canonical bytes and identity digest as
well. `check_key` refuses a key that its fields do not reproduce. `key_pattern(*labels)` returns
the JSON Schema pattern a field uses: one alternative per accepted kind, fixing the label, the
kind code, the version and the variant. It covers the core kinds. A producer names its own kinds,
alone or with core kinds, by passing its merged registry:
`key_pattern("bdoc", registry=REGISTRY)`. An unregistered label is refused as
`registry.unknown_kind`. `version_digest`, `text_digest` and `name_digest` return
a version digest, an integrity digest of text, and the frozen digest of label-derived vault note
names. None of them is a key. A payload that is no valid record keeps a producer-native
`payload-` identifier (`contracts.anchors.payload_id`).

Every dictionary, deduplication and publication boundary applies the conflict rule. A `Ledger`
admits an exact repeat of canonical bytes and refuses other bytes under one key, and `admit` does
the same for keyed rows. The ontology's concepts, proposals and relationships, graph reference
nodes, corpus hubs, anchor outcomes, statement evidence, map nodes and edges and review logs use
them. A catalog refuses one passage key twice, and every record refuses duplicate keys.

Concept and entity IRIs are the namespace and the key's text form, such as
`urn:book-ocr:ontology:c-001...`. The native scheme, class and property IRIs stay specific to the
source (`urn:book-ocr:ontology:<source sha256>:native`). Entity notes are named
`ontology/entities/<entity key>.md`. Concept, scheme and reference notes keep their label-derived
names. Note names never differ only by case: names are compared without case, a profile refuses
two paths that one case-insensitive filesystem would merge, and validation reports them.

The key-module API also derives keys from canonical bytes or a retained identity digest, checks
typed and scoped references and instance dependencies, and reconciles batches:

```python
from kn_ontology.keys import CORE, KeySpace, Record

keys = KeySpace()
example = CORE.kinds[0].positive[0]
fields = keys.parse_input(example.raw)
identity = keys.derive("c", fields)
assert identity.text == example.key
assert keys.from_canonical("c", identity.canonical) == identity
assert keys.from_digest("c", identity.digest) == example.key
binary = keys.to_bytes(example.key)
assert keys.kind(binary).label == "c"
assert keys.to_text(binary) == example.key
assert keys.reconcile([Record(example.key, fields)]) == {example.key: b""}
```

Project the declared members explicitly. Use `canonical(label, fields)` for the validated
ASCII bytes. Use Python `Decimal` for typed prices or supply a canonical decimal string.
Collections take lists. A union carries `type` and `value`. A partial date carries `precision`
(`year` or `month`) and `value`. A scoped reference carries `key` and `scope`. A native reference
uses separate typed source and native members. `Value(type="opaque", prefix=...)` declares a UUIDv7
and `Value(type="archive", prefix=...)` a UUIDv5 that an archive format froze, such as
`urn:uuid:<uuid>`. Each accepts only its prefix and the lowercase hyphenated form. Use
`parse_input` for JSON so repeated names cannot disappear. `KeyErrorDetail.category` and `.stage`
identify a refusal.

Only use `from_digest` with a trusted SHA-256 of the exact canonical bytes. A layout T recipe
requires a retained UTC day or its identifying instant in `time`. Supplying both checks their
agreement. With fields, `derive` computes that day and checks an optional `day` argument.
`reference(rule, value, scope=..., fields=...)` checks a direct or scoped reference against
its declared `Value`, the expected scope and any identifying fields supplied. Use
`check_dependencies` on the complete key-to-target map, including roots. Existence checks
against a store remain the caller's responsibility.

`reconcile` validates a batch in input order. Include any authoritative rows first. Supply fields
or verified retained digests and the required day. It compares canonical bytes when available
and returns a fresh mapping of key to attribute bytes only when every check passes. Extensions
can declare first-seen attributes, one named writer, or a named deterministic aggregation
function supplied via `aggregators`. Use pure aggregation functions. Store transactions and
writer authorization belong to the caller.

### Allocation history and verification

[Registry](../../../src/kn_ontology/contracts/key_registry.py) snapshots serialize all fields,
including defaults, vectors, lifecycle metadata, Unicode pins and allocations, as compact
key-sorted ASCII JSON. Kinds and allocations are in numeric order. Recipe members and vectors
keep declaration order. Pin `CORE.canonical()` and its full SHA-256 `CORE.digest`. The digest
of the 21 kn-ontology allocations is
`7136d962675b9cbb23b0aa4aed66123f6ff2ecb76889223142445ce4362f10ff`.

- `schema_version` is the lowest version that holds the recipe types in use: `1.1.0` with an
  `archive` type anywhere in a recipe, otherwise `1.0.0`. `extend` sets it, and a registry that
  declares another version is refused. Snapshots without the type, `CORE` included, keep their
  bytes and digest. A `3.0.0` reader refuses a `1.1.0` snapshot.
- Load pinned bytes with `Registry.read(data, digest)`. Combine producers with
  `CORE.extend(*kinds, allocations=...)`. Pass all prior verified producer snapshots in
  `KeySpace(merged, history=prior)`. Construction checks the core, historical allocations,
  kind definitions, recursion and each registration's vectors. Reserve codes 0x7F0 through
  0x7FF for explicit `test_mode=True` instances.
- Use `merged.verify(producing, digest)` before ingesting an artifact with a newer reader.
  Keep retired kinds in the manifest. Their keys still decode and verify.
- The [Unicode tables](../../../src/kn_ontology/keys/unicode15.json) pin assignment, whitespace,
  full folding and NFKC_Casefold mappings. Reproduce them with CPython 3.12 and
  `.venv/bin/python -m kn_ontology.devtools.unicode_tables`. NFC applies only to the pinned
  repertoire. The table digest is verified on import.
- The [identifier inventory](../../../tests/keys/inventory.tsv) declares a role and a
  disposition for every site, including nested references and rendered names: `registered` for a
  key issued through a registered recipe, `keep` for a digest, locator or logical identifier
  whose form stays, and `native` for a producer-native identifier. The
  [AST check](../../../src/kn_ontology/devtools/identifier_inventory.py) compares call counts
  by module, enclosing function and helper, including every call into the key module, plus
  identifier declarations and rendered paths. It refuses any other disposition, and a hash
  primitive outside `keys/` that computes anything but an integrity digest. A new hash, UUID or
  derivation site needs review. This static check covers the code patterns it recognizes. It
  cannot infer identity semantics from arbitrary dynamic Python.
- Run `make ci` for the inventory, vector, conflict, evolution and compatibility checks. The
  [coverage matrix](identifier-coverage.md) assigns cases by repository and task.

### Release compatibility

`FAMILIES` is the default binding. Its order and members, the default `schema_exports()`
selection, and the five schema bytes stay fixed within a major release, so a consumer that
composes its catalog from `FAMILIES` keeps the same five schemas. Other record families join
`EXTENSION_FAMILIES` with their own schema IDs or versions. A consumer opts in explicitly, for
example with `schema_exports(FAMILIES + EXTENSION_FAMILIES)`. `published_families()` lists both
groups, and the repository commits a schema for each. `schema_exports` refuses two families that
would export one path, so an extension cannot replace a default schema. A family whose records
carry keys of the 3.0.0 scheme is at major version `2.0.0`; the others stay at `1.0.0`. In the
default binding, ontology, taxonomy mappings, knowledge graph and corpus graph are `2.0.0`, and
term candidates hold no identifier and stay `1.0.0`. The extensions are:

| Family | Version | Record |
| --- | --- | --- |
| `kn-ontology.source-snapshot` | `2.0.0` | [Source snapshot](source-snapshots.md#manifest) manifest |
| `kn-ontology.evidence-anchors` | `2.0.0` | [Evidence anchor](evidence-anchors.md#evidence-record) record |
| `kn-ontology.domain-profile` | `1.0.0` | [Domain profile](domain-profiles.md#profiles) |
| `kn-ontology.statements` | `2.0.0` | [Statement record](domain-profiles.md#statement-record) |
| `kn-ontology.passage-catalog` | `2.0.0` | [Passage catalog](passage-index.md#reuse-and-export) |
| `kn-ontology.knowledge-map` | `2.0.0` | [Knowledge map](knowledge-maps.md#traversal-and-exports) |
| `kn-ontology.coverage-profile` | `1.0.0` | [Coverage profile](coverage-profiles.md) |
| `kn-ontology.coverage-report`, `kn-ontology.coverage-review` | `2.0.0` | [Coverage report and review](coverage-profiles.md) |
| `kn-ontology.key-registry` | `1.0.0`, `1.1.0` | [Key allocation manifest](#allocation-history-and-verification) |

book-ocr pins one exact kn-ontology ref, and KN Event Horizon and loc-lm-bench inherit it. An
application that imports the extended Python API in the same environment must resolve that same
ref. If book-ocr pins another ref, move book-ocr's pin first or exchange records between
separate environments. Each release names its Git ref, distribution version, the record family
versions it supports, and any removal or migration. The baseline is not regenerated to accept a
regression. Only a new major release replaces it.

The current release is `3.1.0`, tagged `v3.1.0`. Its [release notes](../../release-notes.md#310)
describe patterns for producer kinds, the archive recipe type and the `1.1.0` key registry schema.
The [`3.0.0` notes](../../release-notes.md#300) map every identifier family to its kind and list
the schema versions, codecs, renamed entity notes, registry digest and reviewed vectors.

Every 3.x release is checked against the reviewed
[release baseline](../../../tests/compatibility/release-v3.0.0.json). It captures the `3.0.0`
surface, catalogs, schemas and planted outputs from a clean runtime-only install of the `3.0.0`
wheel. It replaced the `2.0.0` baseline, because kn-ontology keeps no records of earlier releases
to read. Before tagging a minor or patch release, run `make capture-release-candidate` and
`make check-compatibility-clean-env`. After tagging, `make capture-release REF=<tag>` reproduces
the bytes of the candidate capture.
`devtools.compatibility` produces and compares these captures:

- **surface** lists each product module's own public names. It records their kinds, class
  members, constructor and function parameters, enum and literal values, and constant values.
  `devtools` is not part of it.
- **catalog** records the `FAMILIES` order, IDs, versions, descriptions, and models, and the
  digest of every default export.
- **extensions** records each `EXTENSION_FAMILIES` entry by schema ID with its version,
  description, and model, and the digest of every extension schema. A later version of a released
  schema ID is listed beside it as `<schema ID>/<version>`.
- **outputs** records concept IDs, every ontology evidence span with its page and note locators,
  and digests of each record family, the SKOS Turtle, lexicon flags, every vault file in all four
  profiles, and the corpus graph. These come from both planted sources with a reviewer-accepted
  reference mapping and producer-neutral vault conventions. It also records the profile
  validator's findings on each rendered vault three ways: intact (none), with no source anchors,
  and checked under another book name. That pins which notes the validator reads and what it
  reports.

Additions are compatible. These include a new module, name, member, enum member, literal value,
parameter with a default, extension family, or output. The check reports anything else, such as
a removed or retyped name, a narrowed call, a reordered positional parameter, or a changed
constant. It also reports a changed `FAMILIES` entry or default export, a changed extension
family or schema, a committed schema file whose bytes differ from the baseline, and a changed
concept ID, locator, or output digest. `project_info().version` reports the installed version.

## Schemes and graphs

Load a checksum-pinned scheme with `taxonomy.input.read_scheme_input` and `load_scheme`.
`taxonomy.align.align` produces mapping proposals and applies recorded verdicts. Store verdicts
with `taxonomy.decisions` under the producer's review lock.

`graph.native.term_graph` creates the evidenced term subgraph. Its SKOS Turtle is available from
`graph.skos.skos_turtle`. The graph model also carries producer-supplied structural and mention
edges.

## Cross-source grouping

`corpus.graph.book_publication` builds a publication from records with matching source identity.
`group_corpus` groups distinct sources by accepted reference identity or explicit review decision,
retaining each member's evidence and note link.

## Views and lexicon

`vault.notes.ontology_notes` returns new Markdown notes keyed by relative path.
`vault.profiles.apply_profile` adds profile metadata and assets. Use `vault.validate.profiles`
to check the resulting view. `PageLinks` and `VaultConventions` let generated notes use the
producer's paths and anchors.

`lexicon.labels.lexicon_flags` and `lexicon.consistency.consistency_flags` return advisory
findings over readable source passages. The producer supplies recognition confusion classes
when available.

The published Turtle namespace and vault property names retain their original spellings so
existing evidence links and downstream readers continue to work.

### Source citations

A producer can name the source in its views. Pass one line of text that a reader reads as a
reference to one source revision, such as book-ocr's author-date citation, beside the source
slug: `apply_profile(..., citation=...)`, `skos_turtle(graph, citation=...)`,
`book_publication(..., citation=...)`, and `RenderedVault(..., citation=...)` for validation.
`port.source_citation` refuses an empty citation, one with a line break, and one with
surrounding whitespace. The citation is display metadata. No concept ID, key, evidence locator,
mapping, grouping decision, or record family carries it, and leaving it out renders every note,
the Turtle, and every finding exactly as the release did.

With a citation, every profile note that has properties gains `citation` and `extended_name`
right after `book`. That covers concept, native and reference taxonomy, scheme, mapping-review,
class, entity, property, vocabulary, proposal, term-candidate, and tag-hierarchy review notes.
The extended name is the note's title, ended with a period unless it already ends a sentence,
then `In:` and the citation (`vault.metadata.extended_name`). This is book-ocr's reading-note
form without a page range. The title is the note's heading text, for example the concept's
label and sense, an entity's label, or a class or property name. The concepts hub has no
properties and stays unchanged. Note bodies, file names, anchors, and assets do not change. The
YAML keeps non-ASCII characters as escapes.

The native SKOS scheme gains `dcterms:bibliographicCitation`, and the `dcterms` prefix is
declared when the scheme has a citation or a redistribution class. `corpus.graph.hub_citations`
returns a cross-source hub note's `citations` list. It holds each member source's citation once
in member order. Two sources with equal citations appear twice, and sources without a citation
are left out. Grouping never reads the citation, so equal citations keep their sources separate.

Profile validation (`vault.validate.citation`) expects these properties exactly when the
`RenderedVault` names a citation. It reports `missing source citation`, `source citation
differs`, `source citation on a vault whose producer supplied none`, and an extended name that
differs from the note title and citation. For open-ontologies, it also reports a Turtle scheme
whose citation differs. The concept and taxonomy property comparisons leave out these two
properties, so each citation problem produces one finding, and any other undeclared property
is still refused. Neither name collides with a property that one of the four profiles defines,
such as `type`, `iri`, `tags`, or the ontomark links.
[Source citation record](../records/0007-source-citation-stage-2-carry-source-citations.md).

## Verification

`make doctor` checks the installed package, `make run` builds the planted ontology, and
`make check-contracts` compares the committed schemas to the catalog.
`make check-compatibility` compares the installed library and the committed schema files to the
release baseline. Both run in `make ci`. `make check-compatibility-clean-env` builds a wheel,
installs it with runtime dependencies only in a new environment, and runs the same check there.
`make capture-release REF=<tag>` captures a released ref the same way, and
`make capture-release-candidate` captures a wheel of the working tree. Each writes under
`$DATA_DIR/compatibility/<run-id>/`.

Run `make ci` for the required checks and `make quality` for the release gate, which adds coverage
with branch measurement enabled and a 90% floor, Markdown lint, and source and wheel builds.

The standalone tests use synthetic Markdown, pinned local CSV and Turtle schemes, and producer
adapters. They check unresolved and ambiguous claims, candidate offsets, graph endpoint roles,
corpus links, lexicon findings, and reviewed taxonomy links and validation in all four vault
profiles. [Standalone release coverage record](../records/0003-evidence-grounded-ontology-standalone-release-coverage.md)

`tests/vault/test_citations.py` renders each profile with and without a citation that contains
non-ASCII text. It checks that only the two properties are added, compares the Turtle, and
plants changed, missing, undeclared, and renamed citations for validation.
`tests/corpus/test_graph.py` checks that equal citations leave the corpus graph unchanged.
