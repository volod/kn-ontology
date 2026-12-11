# 0011 -- stage-2-index-source-passages

## Work contract

```markdown
#### stage-2-index-source-passages

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: CLEAR
- Dependencies: [Text evidence references](current/evidence-anchors.md#references-and-selectors)
  that open each hit.
- User-visible outcome: A reader can search original text and normalized aliases in one index
  and open exactly where each hit came from.
- Scope boundary: Passage catalog, deterministic lexical baseline, and source/language filters.
  Producer input determines the audience and text normalization provenance.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/passages/`.
- Execution path: Index admitted Markdown passages from two book artifacts and a plain text source.
  Plant multilingual aliases, identical labels, nested sections, and a partial corpus.
- Acceptance gates: Correct top hits and matched aliases with exact anchors. Stable ties and output
  under reorder and replay. Reusing unchanged source partitions matches a clean rebuild. Check
  retained and revised passage identity and absence of withheld content from results and totals.
  Return partial-input diagnostics with scoped results.
- Documentation target: Add a passage API reference under [current-state areas](current.md#areas).
```

## Implementation and decisions

- `build_passage_catalog` builds source partitions from the producer's exact admitted spans and
  aliases. It shares artifact integrity checks and text slicing with the evidence resolver, and
  reads each selected artifact once per partition. A retained passage keeps its logical ID and
  text revision ID when its source changes elsewhere. An edit changes the passage's text revision
  ID, and each cited anchor follows the current source revision and offsets.
- Reuse requires the same collection, source revision, and digest of admitted inputs. Changed
  spans, placement, aliases, or provenance trigger a rebuild, and input failures trigger a retry.
- `PassageIndex` uses an in-memory lexical index with deterministic ranking and exact source and
  passage-language filters. The implementation preserves Unicode combining marks within tokens
  and reports the matched text terms, phrase matches, and producer-supplied alias provenance.
- `PassageCatalog` is an opt-in `kn-ontology.passage-catalog` version `1.0.0` record.
  `make generate-contracts` exported the schema and the compatibility check matched the release
  baseline.

## Acceptance evidence

Status is accepted.

- `make index-source-passages RUN_ID=20261211-passages-final` passed all nine checks in
  `$DATA_DIR/stage-2/20261211-passages-final/passages/report.json`. The run indexed eight
  passages across two Markdown books and a plain-text source, with nested sections and
  French and Ukrainian aliases. Both aliases led to the original English passage with their own
  provenance. All eight exact anchors opened the recorded text.
- The two `Sensor` passages tied in source order and kept separate identities. The edited book
  kept the retained passage's text revision ID as its offsets moved. Its revised setting got
  a new text revision ID. Reusing the thermal book and plain-text partitions skipped their
  artifact reads and gave byte-identical output to the clean rebuild.
- The withheld book and withheld span contributed no catalog entries, aliases, hits, or
  counts. Reusing a catalog from a broader scope reproduced the clean, narrower catalog.
  The unfiltered query reported the carried-forward plain text and the missing expected source
  as partial input. The thermal-only query reported one hit over two passages with complete
  input.
- Reordered source, artifact, passage, and alias inputs gave byte-identical catalogs and
  results. Runs `20261211-passages-hash17` and `20261211-passages-hash29` used
  `PYTHONHASHSEED=17` and `29` with the same Make target. `cmp` found identical
  `initial.json`, `catalog.json`, `queries.json`, and `report.json`.
- `make ci` passed with 288 tests. This includes regression coverage for stale inputs,
  unreadable and tampered artifacts, invalid UTF-8, out-of-range spans, recovery on retry, and
  narrower admission. `make quality` passed with 94.69% coverage, Markdown lint, and package
  builds using a writable offline uv cache seeded with the existing setuptools artifacts.
  The quality output is in the run's `quality.log`.

## Handoff

- Plan count fell from 9 to 8 tasks, all in the agent lane. `stage-2-project-knowledge-maps`
  is next in plan priority. Its dependency and the one for `stage-2-evaluate-arxiv-int-adapter`
  now link to the [passage API](../current/passage-index.md).
- The registry links the passage index under `corpus-index-and-maps`. The combined capability
  remains planned while map projection is open.
