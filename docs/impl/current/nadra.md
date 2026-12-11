# Nadra books and texts pilot

Run `make pilot-nadra-books-and-texts RUN_ID=<run-id>` with a new or empty output directory.
The offline pilot writes to `$DATA_DIR/stage-2/<run-id>/nadra/`. It starts with 11 admitted
passages from two synthetic book publications and one plain-text field note. One new plain-text
test log brings the corpus to four sources and 12 passages.

## Follow an answer or finding

| Artifact | What to look for |
| --- | --- |
| `initial/source.md` | Open the orchard definition of a mulch basin at its original text span. Book citations include both page and note locators. |
| `initial/cross-source.md` and `initial/topic.md` | Follow the accepted alignment from mulch basin in the orchard book to leaf collar in the terrace book, then follow the drainage statement to the stone-lined outlet. `report.json` records the corresponding node, edge, and reference IDs. |
| `initial/review.md` | Inspect the field crew's proposed runoff effect. It remains unverified. |
| `initial/coverage.json` and `updated/coverage.json` | The bucket-test log closes only the gauge-verification gap. The original `gap-review.json` still records the earlier finding and its snapshot. |
| `withheld-book/` | The audience view omits the terrace book's passages, alignment, drainage claim, and facet counts. Searching for its unique term `downhill` returns zero hits. |
| `unreadable-page/` | An undecodable book artifact has a catalog diagnostic and a page locator in `passage-inputs.json`. It changes the gauge finding to unknown input. |
| `protocol.json`, `comparison.json`, and `index-costs.json` | Inspect the pinned questions, support labels, ranked citations and follow-ups, and index measurements. |

## Nadra integration

1. Record book-ocr source bytes, stable source IDs, and the publication's citation in a
   [snapshot](source-snapshots.md). Use producer-normalized UTF-8 text for supplemental
   sources. Supply stable document and section keys and original page and note locators
   in the [passage specifications](passage-index.md#building-the-catalog).
2. Build the admitted catalog for the audience, then project the four
   [knowledge maps](knowledge-maps.md). Use the scoped index for search. Open any cited
   evidence with the same admission policy and the
   [evidence resolver](evidence-anchors.md). The catalog and map references name the exact
   source revision, artifact digest, and half-open character span.
3. Pin a domain vocabulary and curator expectations, then evaluate and rank
   [coverage findings](coverage-profiles.md). Write expectation text and criteria suitable
   for that audience. Preserve review records with their original snapshot and rebuild the
   affected passage partition when new evidence arrives.

Nadra owns indexing jobs, corpus and review storage, rights, access policy, and the curator
workflow. The pilot's `store/` is the producer-side artifact store with every synthetic
source. Its narrow projections demonstrate audience-scoped outputs. Access to the manifest
and underlying source bytes follows Nadra's own policy.

## Measured defaults

Under the same cap of ten passages per question, lexical search retrieved all supporting
spans for three of four questions. Reviewed expansion answered all four and lifted aggregate
evidence recall from 67% to 100%. Precision moved from 36% to 33% and passage openings rose
from 11 to 18. Use lexical search as the default and offer reviewed expansion for cross-source
questions.

The triage comparison used six shared expectations, up to three passages per expectation,
and three follow-ups. A replay of the planted curator labels scored the lexical flags.
The coverage queue found all three actionable items, up from two, with both precision and
recall rising from 67% to 100%. Passage openings fell from 14 to six. Offer the ranked
queue by default when a curator has defined a coverage profile.

On the four-source update, trusted partition reuse read one artifact instead of four and
reproduced the full index's catalog and search results. Median catalog and lexical-index build
time was 0.31 ms with reuse and 0.68 ms for a full build. Peak traced Python allocations were
36,352 and 61,028 bytes respectively. Prefer reuse for a compatible previous catalog.
These measurements cover the warm, offline fixture and exclude source publication, map
projection, and operator time. See the
[task record](../records/0016-nadra-corpus-organization-stage-2-pilot-nadra-books-and-texts.md).
