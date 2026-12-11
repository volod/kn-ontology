# arxiv-int interchange trial

Run `make evaluate-arxiv-int-adapter RUN_ID=<run-id>` with a new or empty output directory.
The trial writes to `$DATA_DIR/stage-2/<run-id>/arxiv-int/`. Its fixture follows the public
occurrence, document, span, and chunk contracts of
[arxiv-int commit 10ae006](https://github.com/volod/arxiv-int/tree/10ae006781577f783e1332906256aa57f7045d3b).
A synthetic two-page pump inspection report was scanned at two paths in two silos. The fixture
includes two Docling renditions of the same content.

| Rendition | Extractor change | Effect on native chunks |
| --- | --- | --- |
| `docling-2.31.0` | Keeps a right single quotation mark and the `fi` ligature from the text layer | Baseline |
| `docling-2.33.0` | Writes an ASCII apostrophe and a plain `fi` | One chunk keeps its ID and offsets with changed text. One chunk ends one character later and gets a new ID. |

Both renditions keep a soft hyphen inside `maintenance` and no-break spaces before units. The
producer's canonical view drops the soft hyphen, so native chunk text differs from the extracted
characters at the same offsets.

## How the producer maps to the interface

| arxiv-int | Shared interface |
| --- | --- |
| Occurrence: silo, relative path, scan | A record in the `arxiv-int:inventory` source, keyed by `occurrence_id` in `source-occurrences.jsonl` |
| Content hash and its `document_id` | The source `arxiv-int:document/<document_id>` |
| Rendition: one extraction snapshot | A revision of that source. Snapshot provenance names the extractor version, chunker, normalizer, and extraction generation. |
| Chunk | A passage keyed by `chunk_id` at its original offsets, with the page of its opening span |
| Span | A text reference with a page locator. The native `span_id` is the block ID. |
| Canonical chunk offsets | A text reference into `normalize/canonical/<normalized-document>.txt` |
| Bounding box, table row and column, sheet, cell range, member path | Record fields of the producer's sidecar rows |

Revision artifacts are the producer's own files, pinned by digest in the
[archive binding](../../../tests/fixtures/arxiv-int/archive.json). `publish` builds snapshot
manifests without storing artifact bytes. Its `NativeReader` opens each recorded file in the
producer's layout, and the resolver checks the bytes against the recorded digest. A file changed
or removed after publication reports `artifact-integrity`. Record references read JSON Lines
rows through [`json_lines_records`](evidence-anchors.md#selector-resolvers).

## Findings

All 20 citations returned for five queries over both renditions matched the producer's own
anchors. Each matched chunk ID, document ID, offsets, exact text, opening page, and chunker ID.
Each citation also resolved both occurrences to the shared content hash. In each rendition, all
18 spans opened their exact characters, and their 36 box, row, and column fields opened as
records. Every canonical reference opened the native chunk text. The run reports a check for
each of these.

The native rendition key `(content_hash, extractor_profile)` is the same for both renditions,
and so is `document_id`. Chunk IDs derive from that document ID, so they do not identify the
rendition either. The chunk with the changed apostrophe has the same native citation row in
both renditions but different text. The interface keeps the two apart. The passage keeps its ID
and gets a new passage revision ID, and its reference names the new source revision. References
to the first rendition report `superseded-revision` and open their original text with
`allow_historical=True`. An unchanged chunk keeps both passage IDs, and only its reference changes.
Statements anchored in each rendition have distinct IDs because their evidence differs.

| Native selector | Crossing |
| --- | --- |
| Character span in the extracted text | Represented as a text selector |
| Span page | Represented as a page locator |
| Pages a chunk covers | Partial: the locator names the opening page. One chunk in each rendition crosses a page break. |
| Canonical (normalized) offsets | Represented as a text selector into the canonical view |
| Bounding box, table row and column | Record fields only. There is no geometry or cell selector. |
| Sheet, cell range, container member path | Record fields only. The fixture does not exercise them. |
| Repeated table header in chunk text | Not representable. Passage text is the exact source slice. The fixture has no table chunk. |

The first run did not find the expected chunk for `maintenance log` because the passage index
split words at the soft hyphen. [Passage search](passage-index.md#searching) now skips
invisible format characters inside words, as the producer's search view does. Unlike that view,
it keeps a zero-width space as a word boundary.

## Inspect the outputs

| Artifact | Contents |
| --- | --- |
| `citations.json` | Each returned citation beside the native citation row, both occurrences, and its checks. Each query's leading chunk |
| `renditions.json` | Native keys, source revisions, how each chunk ID changed, and historical resolution |
| `spans.json` | Span text and record-field resolution, and canonical-view references |
| `selector-gaps.json` | The selector table above with observed counts |
| `statements.json`, `statements/`, `profile.json` | Quote-anchored readings for each rendition and the domain profile |
| `diagnostic-controls.json` | `out-of-range`, `unknown-record`, `artifact-integrity`, and `unit` probes |
| `snapshots/`, `catalogs/` | One snapshot manifest and passage catalog per rendition |
| `report.json` | Checks for identity formulas, lineage, citations, replay, and that no native bytes were copied |

## Adapter contract

Replay another export with
`.venv/bin/python -m kn_ontology.devtools.arxiv_int.run --archive <dir> --out <dir>`. The binding
names the producer commit, the collection, one inventory scan, and each rendition in order. Each
rendition lists its extraction generation and snapshot, extractor and tool version, normalizer
and chunker IDs, and SHA-256 pins for its files. JSON Lines rows use the producer's contract
columns beside its metadata sidecars. The trial accepts one document per rendition. It
recomputes the pinned occurrence, document, span, and chunk ID formulas and reports a mismatch.

An exporter must bind each native citation to the extraction snapshot it came from. A
`chunkId` with offsets can open different text after a re-extraction. A source per document that
includes shared partition files would also expose the rows of other documents through record
references. A multi-document export needs per-document rows or a key-restricted record catalog.
Passage languages carry the producer's ISO 639-3 codes, such as `eng`.

The fixture was authored from the pinned contracts, not produced by running arxiv-int. Lexical
ranking differs from arxiv-int's search, so the trial compares anchors and not rankings. arxiv-int
owns archive operations, ODCS, its store, facts, search, and whether to adopt this exchange. See
the [acceptance record](../records/0019-structured-and-media-pilots-stage-2-evaluate-arxiv-int-adapter.md).
