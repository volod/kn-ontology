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
schemas cover [ontology](../../../schemas/kn-ontology.ontology/1.0.0.schema.json),
[term candidates](../../../schemas/kn-ontology.term-candidates/1.0.0.schema.json),
[taxonomy mappings](../../../schemas/kn-ontology.taxonomy-mappings/1.0.0.schema.json),
[knowledge graph](../../../schemas/kn-ontology.knowledge-graph/1.0.0.schema.json),
and [corpus graph](../../../schemas/kn-ontology.corpus-graph/1.0.0.schema.json).

### Content keys

Use [kn_ontology.keys](../../../src/kn_ontology/keys/__init__.py) for the
[identifier scheme](../../design/identifiers.md). The opt-in library and
[registry schema](../../../schemas/kn-ontology.key-registry/1.0.0.schema.json) are available
alongside the released record codecs. All existing writers still emit their `2.x` identifiers.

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

The [initial recipes](../../../src/kn_ontology/keys/_core.py) all use layout P. Each includes
`source_sha256`. The concept kind `c` (1) takes the printed label and a full digest of immutable
sense evidence. The producer supplies the discriminator independently of display order.
Directed `r` (2) takes the relationship kind and two concept keys in subject and object order.
Symmetric `related` (3) takes a set of two distinct concept keys. The proposal kind `q` (4)
identifies a claim by its source block, kind, reason, method, label, optional relation and
endpoint labels. The core refuses conflicting attributes.

Project the declared members explicitly. Use `canonical(label, fields)` for the validated
ASCII bytes. Use Python `Decimal` for typed prices or supply a canonical decimal string.
Collections take lists. A union carries `type` and `value`. A partial date carries `precision`
(`year` or `month`) and `value`. A scoped reference carries `key` and `scope`. A native reference
uses separate typed source and native members. Use `parse_input` for JSON so repeated names
cannot disappear. `KeyErrorDetail.category` and `.stage` identify a refusal.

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
keep declaration order. Pin `CORE.canonical()` and its full SHA-256 `CORE.digest`. The initial
digest is `6f5fa95aa88557a767003f3f45a53ac9606497079905a62a1cbc6c0ea8d1661c`.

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
- The [identifier inventory](../../../tests/keys/inventory.tsv) declares roles and dispositions
  for the legacy sites, including nested references and rendered names. The
  [AST check](../../../src/kn_ontology/devtools/identifier_inventory.py) compares call counts
  by module, enclosing function and helper, plus identifier declarations and rendered paths.
  A new hash, UUID or legacy helper site needs review. This static check covers the code patterns
  it recognizes. It cannot infer identity semantics from arbitrary dynamic Python.
- Run `make ci` for the inventory, vector, conflict, evolution and compatibility checks. The
  [coverage matrix](identifier-coverage.md) assigns cases by repository and task.

### Release compatibility

`FAMILIES` is the default binding. Its order and members, the default `schema_exports()`
selection, and the five schema bytes stay fixed within a major release, so a consumer that
composes its catalog from `FAMILIES` keeps the same five schemas. Other record families join
`EXTENSION_FAMILIES` with their own schema IDs or versions. A consumer opts in explicitly, for
example with `schema_exports(FAMILIES + EXTENSION_FAMILIES)`. `published_families()` lists both
groups, and the repository commits a schema for each. `schema_exports` refuses two families that
would export one path, so an extension cannot replace a default schema. Each extension is version
`1.0.0`:

| Family | Record |
| --- | --- |
| `kn-ontology.source-snapshot` | [Source snapshot](source-snapshots.md#manifest) manifest |
| `kn-ontology.evidence-anchors` | [Evidence anchor](evidence-anchors.md#evidence-record) record |
| `kn-ontology.domain-profile` | [Domain profile](domain-profiles.md#profiles) |
| `kn-ontology.statements` | [Statement record](domain-profiles.md#statement-record) |
| `kn-ontology.passage-catalog` | [Passage catalog](passage-index.md#reuse-and-export) |
| `kn-ontology.knowledge-map` | [Knowledge map](knowledge-maps.md#traversal-and-exports) |
| `kn-ontology.coverage-profile`, `kn-ontology.coverage-report`, `kn-ontology.coverage-review` | [Coverage profile, report, and review](coverage-profiles.md) |
| `kn-ontology.key-registry` | [Key allocation manifest](#allocation-history-and-verification) |

book-ocr pins one exact kn-ontology ref, and KN Event Horizon and loc-lm-bench inherit it. An
application that imports the extended Python API in the same environment must resolve that same
ref. If book-ocr pins another ref, move book-ocr's pin first or exchange records between
separate environments. Each release names its Git ref, distribution version, the record family
versions it supports, and any removal or migration. The baseline is not regenerated to accept a
regression. Only a new major release replaces it.

The [release baseline](../../../tests/compatibility/release-v2.0.0.json) captures `2.0.0` from a
clean runtime-only install. `devtools.compatibility` produces and compares these captures:

- **surface** lists each product module's own public names. It records their kinds, class
  members, constructor and function parameters, enum and literal values, and constant values.
  `devtools` is not part of it.
- **catalog** records the `FAMILIES` order, IDs, versions, descriptions, and models, and the
  digest of every default export.
- **extensions** records each `EXTENSION_FAMILIES` entry by schema ID with its version,
  description, and model, and the digest of every extension schema.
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
