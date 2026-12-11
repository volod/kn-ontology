# 0019 -- Evaluate an arxiv-int adapter

## Work contract

```markdown
#### stage-2-evaluate-arxiv-int-adapter (optional)

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Research: yes
- Dependencies: A pinned, redistributable arxiv-int corpus artifact or a fixture from its public
  anchor and rendition contracts. The trial uses the
  [passage catalog](current/passage-index.md#building-the-catalog). Statements use the
  [domain profile validator](current/domain-profiles.md#validating).
- User-visible outcome: arxiv-int can decide whether to expose its evidence through the shared
  interface without duplicating its archive or evidence model.
- Scope boundary: A small interchange trial. arxiv-int owns archive operations, the ODCS registry,
  relational database, canonical facts, and existing search.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/arxiv-int/`.
- Execution path: Try two occurrences of the same archived file and a second rendition with an
  updated extractor fingerprint. Compare native anchors to returned citations.
- Acceptance gates: Preserve path/occurrence identity, shared content ID, rendition identity, and
  resolvable source spans. Record any native selector that cannot be represented. Material lineage
  loss is a valid negative result and leaves the consumer's native interface in place.
- Documentation target: [Current-state areas](current.md#areas) for an adopted handoff or the
  [closed-research register](future-research.md) for a negative result.
```

## Implementation and decisions

`kn_ontology.devtools.arxiv_int` replays a fixture that follows the public contracts of
[arxiv-int commit 10ae006](https://github.com/volod/arxiv-int/tree/10ae006781577f783e1332906256aa57f7045d3b).
The fixture holds one synthetic two-page inspection report at two occurrences in two silos. It
has two Docling renditions of that content, `2.31.0` and `2.33.0`. The local permission policy
refused to execute the cloned producer code. The fixture was therefore authored without running
arxiv-int. An authoring script ported the inventory, document, span, and chunk ID formulas from
the pinned source. It also ported the Docling payload adapter, the extraction and chunk row
construction, the canonical view, and the prose chunker. The Docling worker payloads under
`worker/` are authored inputs. The archived PDF is ASCII and its SHA-256 is the content hash.
Only the four extracted and canonical text artifacts are UTF-8. A fixture-local
`.gitattributes` marks the PDF binary because its cross-reference entries end in a space. The
authoring script is kept with the run evidence and regenerates the committed fixture byte for
byte.

The content hash maps to one source, and each rendition is a revision of it. The inventory is a
second source whose rows name every occurrence. Snapshots record the producer's files by digest
without storing their bytes, and `NativeReader` opens them in place. Each native chunk becomes
a passage at its original offsets with the page of its opening span. Native spans become text
references. Their boxes and table coordinates stay record fields. Canonical chunk offsets open in
the producer's canonical view. Three readings anchored to exact quotes pass the domain profile
validator in each rendition.

The first acceptance run failed `expected_leads`. For `maintenance log`, chunk 0 led in both
renditions instead of chunk 2, because passage search split `mainte` and `nance` at a soft
hyphen. A failing regression case came first. Passage search now skips Unicode format characters
inside words, as the producer's canonical view does. A zero-width space still separates words
because it marks a boundary in scripts written without spaces. The trial also added
`anchors.selectors.json_lines_records` beside `json_records`, so producers with JSON Lines rows
need no private record reader. A refactor kept both functions under the complexity gate.

The specification now states that an arxiv-int citation must name its extraction, and the
registry links the trial. No contract, schema, or default output changed.

## Acceptance evidence

Status: accepted. The research result is positive: the fixture showed no material lineage loss.

- `make evaluate-arxiv-int-adapter RUN_ID=0019-arxiv-int-final` passed all 12 checks. The same
  target with `RUN_ID=0019-arxiv-int-replay` produced the same 14 files byte for byte. Each run
  also rebuilds its outputs from a fresh read and compares them. Outputs are under
  `$DATA_DIR/stage-2/<run-id>/arxiv-int/`. The authoring script is under
  `$DATA_DIR/stage-2/0019-arxiv-int-final/authoring/`.
- Path and occurrence identity: every returned citation resolved both inventory rows,
  `field-archive` and `site-share`, with their scan ID and the shared content hash.
- Shared content ID: both renditions are revisions of one source,
  `arxiv-int:document/388183eee55d...`. Passages are not repeated per occurrence.
- Rendition identity: the two renditions have distinct revisions and snapshots. The native key
  `(content_hash, extractor_profile)` and `document_id` are the same for both. One chunk kept its
  native ID and citation row while its text changed. The interface kept its passage ID, gave it a
  new passage revision ID, and named the new revision. An unchanged chunk kept both passage IDs.
  All three first-rendition passage references reported `superseded-revision` and opened their
  exact text with `allow_historical=True`. Statement IDs differ between renditions.
- Resolvable source spans: all 20 citations from five queries matched the native chunk, document,
  offsets, text, page, and chunker. In each rendition all 18 spans opened exactly, their 36 record
  fields matched, and the three canonical references opened the native chunk text.
- Selector gaps are in `selector-gaps.json` and the
  [handoff page](../current/arxiv-int.md#findings). Page coverage is partial for one chunk per
  rendition. Boxes and table rows and columns cross only as record fields. Sheets, cell ranges,
  member paths, and repeated table headers were not exercised.
- `diagnostic-controls.json` reports `out-of-range`, `unknown-record`, `artifact-integrity`, and
  `unit` for the four probes. The identity formulas reproduced every native ID. No output file
  shares a digest with a native artifact or the content hash.
- `.venv/bin/python -m pytest tests/devtools/test_arxiv_int_trial.py --tb=short` passed all
  seven tests. `make ci` passed all 359 tests and release compatibility. `make quality` passed
  with 94 percent total coverage and built the package. `make lint-md` and `git diff --check`
  passed.

## Handoff

`make plan-status` moved from one CLEAR agent task to zero tasks in either lane. The registry
keeps `structured-and-media-pilots` shipped and links the
[arxiv-int interchange trial](../current/arxiv-int.md). arxiv-int owns adoption. A regeneration
of the fixture with the pinned producer code and a multi-document export remain unverified.
