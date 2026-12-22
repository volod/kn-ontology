# Passage Index

A producer supplies the passages a reader may search. The index searches exact source text
and normalized aliases together and gives each hit a [text evidence reference](evidence-anchors.md)
into the [source snapshot](source-snapshots.md). The
[specification](../../design/spec.md#corpus-indexing-and-knowledge-maps) describes retrieval
and the knowledge maps.

## Building the catalog

Call `passages.build.build_passage_catalog(snapshot, reader, sources, completeness=..., reuse=...)`
with the same snapshot and artifact reader used to open the evidence. The producer's audience
scope is the set of `contracts.passages.SourcePassages` rows, including the exact spans and
aliases admitted for each source. Supply `complete` or `partial` for that scope. The snapshot can
cover a broader collection.

Each input pins a current `source_id` and `revision_id` and holds its admitted `PassageSpec` rows.
An expected source with missing input is represented by a row with just its `source_id`. A
pinned revision with an empty list of spans declares that the scope contains no passages for
that source. Each span has:

| Field | Meaning |
| --- | --- |
| `document_id`, `key` | Stable producer keys for the document and a passage within it |
| `section_path` | Ordered section IDs from the outer section to the innermost one |
| `ordinal` | Unique source-wide order for passages across documents |
| `language` | The language tag of the original text |
| `aliases` | Search labels with their own language tags and pinned normalization provenance |
| `artifact`, `selector` | Revision artifact path and a half-open character span with optional page and note locators |

The builder reads and checks the digest of each selected UTF-8 artifact once per source
partition. It stores the original characters, including any Markdown admitted in the span.
Document boundaries, sections, and spans come from the producer. Duplicate source IDs, passage
keys within a document, and passage ordinals within a source are refused.

A `passage_id` is the `pass` [content key](product-core.md#content-keys) of the source ID, document
ID, and passage key. A `passage_revision_id` is the `prev` key of that passage key and the SHA-256
of the exact text. A catalog refuses one passage key in two places. Moving a retained passage within
its artifact or updating its aliases keeps both IDs. Editing the passage text changes its passage
revision ID. Every `reference` uses the current source revision, recorded artifact digest, and exact
selector. Open it with `EvidenceResolver.resolve(hit.passage.reference)` and the reader's audience
policy.

### Reuse and export

`reuse` accepts a previous trusted catalog from the producer, including one read with
`PassageCatalog.model_validate_json`. A partition is reusable in the same collection when the
source revision and the digest of the admitted specifications both match. The digest includes
the spans, locators, placement, languages, aliases, and normalization provenance. Reordering the
input or repeating an identical alias does not change it. A subset, changed selector, or changed
alias rebuilds that partition. Partitions with failed passages are retried on the next build.
A reused partition skips artifact reads. Omit `reuse` when rechecking the backing store.

`PassageCatalog.passages()` lists every passage in partition order.
`build.catalog_bytes(catalog)` writes canonical ASCII JSON. `PassageCatalog` is the opt-in
`kn-ontology.passage-catalog` family, version `2.0.0`, with a
[committed schema](../../../schemas/kn-ontology.passage-catalog/2.0.0.schema.json).

## Searching

`passages.search.PassageIndex(catalog).search(query, source_ids=..., languages=..., limit=10)`
returns a `PassageSearchResult`. Filters match source IDs and passage language tags. Language tags
compare case-insensitively as whole tags. An English passage with a French alias can be found
with the French phrase while filtering for English.

The baseline normalizes case and Unicode and compares letter and digit tokens, retaining
combining marks attached to those tokens. Invisible format characters inside a word, such as
a soft hyphen kept by a PDF text layer, are skipped, so `mainte` and `nance` around a soft
hyphen match `maintenance`. A zero-width space still separates words. Hits return the original
characters. A passage is a candidate if its text or aliases match
a query term. Ranking prefers more distinct query terms matched, then an exact alias token
sequence, then a contiguous text phrase, then more distinct query terms matched in the text.
Remaining ties follow source ID and source order. Hits include the original passage,
matched text terms, whether the text contained the phrase, the matched aliases and their
provenance, and the total number of distinct query terms matched.

`total` counts all matching passages before the limit. `passage_count` and `source_count`
count the searchable passages and the sources they represent after filtering, independent of
the query. Empty or punctuation-only queries return zero hits and still report scoped counts.

### Incomplete input

A result is `partial` if the producer declares a partial scope or the filtered scope contains
one of these diagnostics. Other searchable passages still appear.

| Code | Meaning |
| --- | --- |
| `scope-partial` | The producer declared partial completeness in this catalog |
| `missing-input` | An expected source was supplied without a revision |
| `missing-source` | A requested source is absent from the snapshot's current view |
| `stale-revision` | The supplied spans were pinned to a different source revision |
| `unrefreshed` | A partial snapshot carried the source forward and its passages are searchable |
| `unknown-artifact` | The revision has no artifact at the specified path |
| `artifact-integrity` | The artifact could not be read or its bytes differ from the manifest |
| `undecodable` | The artifact is invalid UTF-8 |
| `out-of-range` | The span extends beyond the decoded text |

Source-level diagnostics follow source filters. They appear across language filters because they
describe the source as a whole. Passage-level diagnostics follow both filters. The scope-level
declaration follows every query. Diagnostics carry only scoped IDs, the passage language when
known, and a code. Omitted sources and spans contribute no text, aliases, hits, or counts.

[Knowledge maps](knowledge-maps.md#audience-scope-and-facets) use the same catalog and lexical
ranking with passage selection from profile facets. To add evidence from the reviewed topic
map, use [reviewed passage expansion](knowledge-maps.md#reviewed-passage-expansion).

## Planted run

`make index-source-passages RUN_ID=<run-id>` indexes two Markdown books and a plain-text source,
then revises one book and carries the plain text forward in a partial snapshot. The fixture
includes nested sections, two independent passages named `Sensor`, French and Ukrainian aliases,
and both a withheld book and a withheld span within an admitted book.

The run writes sample catalogs and queries under `$DATA_DIR/passages/<run-id>/`. The
`report.json` checks top hits, exact anchors, scoped counts, filtered diagnostics, retained and
edited identities, and byte equality after reorder and replay. It also checks reused partitions
against a clean rebuild and narrows a previously broader catalog to verify admission during reuse.
The run requires a new or empty output folder.

The [search tests](../../../tests/passages/test_search.py) cover lexical scoring, filters,
format characters inside words, and reuse. The
[build tests](../../../tests/passages/test_build.py) cover stale inputs, unreadable text, and
retry. The [contract test](../../../tests/contracts/test_passages.py) checks
the opt-in schema and catalog round-trip. The
[task record](../records/0011-corpus-index-and-maps-stage-2-index-source-passages.md) holds the
acceptance evidence.
