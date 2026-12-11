# 0007 -- stage-2-carry-source-citations

## Work contract

```markdown
#### stage-2-carry-source-citations

- Serves: `source-citation` -- [Source citations in views](../design/spec.md#source-citations-in-views)
- Agent status: CLEAR
- Dependencies: book-ocr adopts the release: it passes its identity record's citation to the
  profiles and then promises the citation on every vault note again; that rollout and its
  package acceptance belong to book-ocr. The
  [release baseline](current/product-core.md#release-compatibility) pins the digest of every
  citation-free vault file in each profile, the Turtle, and the records. It holds no validator
  findings yet: extend the probe and recapture from the release ref before comparing them.
- User-visible outcome: Every concept, taxonomy, mapping-review, typed, and review note names
  its source's citation and extended name, and the SKOS scheme names the citation, whenever the
  producer supplies one.
- Scope boundary: An optional citation through the producer port, the four profile renderers
  and their validation, cross-source hub notes, and the native SKOS export. No record contract,
  concept ID, evidence locator, or grouping rule changes, and nothing changes for a producer that
  supplies no citation. Citation rules and source identification stay with the producer.
- Data and artifact paths: `src/kn_ontology/port.py`, `src/kn_ontology/vault/`,
  `src/kn_ontology/graph/skos.py`, `src/kn_ontology/corpus/`, and `tests/`.
- Execution path: Carry the citation beside the source slug the profiles already take, add the
  two properties to every rendered note and the hub `citations` list, and extend the expected
  properties the validator compares. Run each profile over the planted source with and without a
  citation, and a two-source fixture whose citations are equal.
- Acceptance gates: Without a citation, rendered notes, Turtle, and findings match the release
  baseline byte for byte. With one, every note carries it and an extended name holding it, the
  Turtle scheme parses and names it, and concept IDs, records, and evidence are unchanged.
  Validation reports a changed, a missing, and an undeclared citation. Two sources with equal
  citations stay separate. A profile that an added property breaks keeps the citation in the
  note body, with the reason recorded.
- Documentation target: [Views and lexicon](current/product-core.md#views-and-lexicon).
```

## Implementation and decisions

- Probe first. `devtools/compatibility/vault.py` now renders each profile to a temporary folder
  together with its source notes, records, and Turtle, and records sorted validator findings in
  three cases: intact, with no source anchors, and checked under another book name.
  `outputs.py` keeps the earlier `vault` digests and adds `findings`. The probe still calls only
  `v1.0.0` interfaces. `scripts/release-compatibility.sh capture v1.0.0` recaptured the
  baseline from the tag before any product change. The new capture equals the committed one
  except for the added `findings` entries.
- Port. `port.source_citation` defines the producer's citation: one non-empty line without
  surrounding whitespace, or None. The producer passes it as a keyword argument beside the source
  slug. It is not a member of the existing protocols, so existing producers still conform.
- Views. `vault.metadata.cited` inserts `citation` and `extended_name` after `book`. With no
  citation, it returns the same properties object. `extended_name` follows book-ocr's
  reading-note form without pages (`<title>. In: <citation>`). Every renderer that writes
  properties calls `cited` with the title it already prints. That covers concept and typed notes
  in `vault/profiles.py`, the four taxonomy note kinds in `vault/taxonomy.py`, and the proposal,
  candidate, and tag-hierarchy review notes. The fixed titles are now named constants
  (`PROPOSALS_TITLE`, `CYCLE_TITLE`, `NATIVE_TITLE`, and others), so the renderer and validator
  share them. The concepts hub has no properties and gets none.
- Validation. `vault/validate/citation.py` compares each checked note's two properties with
  the `RenderedVault.citation`. It uses an expected extended name taken from the record for
  concepts, from the re-rendered taxonomy notes, from the shared title constants, or from the
  typed note's name or label. If it cannot work out a title, it accepts any extended name that
  ends in the citation. The existing exact concept and taxonomy comparisons leave out the two
  keys, so each citation problem produces one finding. The asset checks moved to
  `vault/validate/assets.py` so `profiles.py` stays under the file-size guideline. That file also
  checks `dcterms:bibliographicCitation` on the native SKOS scheme. `PROFILE_CHECK` names the
  shared check ID.
- SKOS and corpus. `skos_turtle(graph, citation=...)` adds the scheme triple and the `dcterms`
  prefix. `BookPublication` gains an optional `citation`. `book_publication(..., citation=...)`
  sets it, and `group_corpus` never reads it. `corpus.graph.hub_citations` builds a hub note's
  `citations` list: one entry per member source in member order, with equal citations kept
  separate. book-ocr renders its hub notes, so placing the list there is book-ocr's rollout.
- Decision: the extended name's title is the note's heading text, not its file name. For
  scheme notes that is `Reference taxonomy`, the heading those notes already print. All public
  additions are keyword-only parameters with defaults or new names, and the surface comparison
  accepts them.
- Negative-result rule: no profile needed the body fallback. Neither added name collides with a
  property that core, tag-ontology, open-ontologies, or ontomark defines, and every profile
  validates clean with the citation.

## Acceptance evidence

Status: accepted.

- Unchanged without a citation: `make check-compatibility` reports `Matches the
  release-v1.0.0.json release baseline.` The baseline now includes validator findings recaptured
  from `v1.0.0`, so rendered notes, assets, Turtle, records, concept IDs, locators, and findings
  all match byte for byte. `make check-compatibility-clean-env` matched on Python 3.12.3 and
  3.13.18 wheels (`$DATA_DIR/stage-2/20261211-citations-final/compatibility/`).
- With a citation: `tests/vault/test_citations.py` renders all four profiles with a non-ASCII
  author-date citation. Every note with properties adds exactly `citation` and an
  `extended_name` that holds it, right after `book`. Bodies, file names, assets, and the concepts
  hub are unchanged, and validation is clean. The Turtle differs only by the `dcterms` prefix and
  one `dcterms:bibliographicCitation` triple, and rdflib parses that triple back to the citation.
  The records and concept IDs are inputs to rendering and do not change.
- Validation reports a changed citation (`source citation differs`), a missing citation
  (`missing source citation`), and an undeclared one (`source citation on a vault whose producer
  supplied none`). Each appears once, without a duplicate property finding. A renamed extended
  name and a stale Turtle citation are also reported. Empty, padded, and multi-line citations,
  including U+2028, are refused.
- Two sources with equal citations: `tests/corpus/test_graph.py` shows that the corpus graph
  bytes equal those without citations and do not contain the citation. The hub keeps both
  sources, and `hub_citations` lists the citation twice in member order.
- Negative control: when the probe's `apply_profile` was patched to pass a citation by default,
  the comparison against the baseline returned 100 findings in the `vault` digests and the new
  `findings` section
  (`$DATA_DIR/stage-2/20261211-citations-final/compatibility/negative-control.txt`).
- `make ci` passed with 155 tests (136 before). `make quality` passed with branch coverage
  above the 90% floor, Markdown lint, and the build.

## Handoff

- Plan: 13 tasks (13 agent, zero human) before; 12 tasks (12 agent, zero human) after.
- `source-citation` is now `shipped` and links to
  [Source citations](../current/product-core.md#source-citations). No open task required this
  one. `stage-2-build-source-snapshots` now links the citation facts from its dependencies; it
  records the citation per revision as a metadata update.
- book-ocr owns the rollout: pass its identity citation to `apply_profile`, `skos_turtle`,
  `book_publication`, and `RenderedVault`, add `hub_citations` to its corpus hub notes, and
  reinstate the citation promise on every vault note with its package acceptance.
- `vault/notes.py` was 289 lines and is now 291 after the two title constants. It was already
  over the guideline, and splitting it is outside this task's scope.
