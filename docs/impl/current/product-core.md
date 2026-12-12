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
