# 0012 -- stage-2-project-knowledge-maps

## Work contract

```markdown
#### stage-2-project-knowledge-maps

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: CLEAR
- Dependencies: The [passage catalog](current/passage-index.md#building-the-catalog) and
  [accepted identities and review state](current/domain-profiles.md#identity).
- User-visible outcome: A reader can switch among topic/prerequisite, source/evidence, and
  reviewed cross-source views using the same snapshot and citations.
- Scope boundary: Reusable projections, bounded neighborhoods, facets, and JSON/Markdown exports.
  Consumers own interactive rendering and authentication.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/maps/`.
- Execution path: Reuse known graph edge roles, reviewed corpus grouping, and Markdown rendering.
  Project a mixed corpus and vary a facet, accepted relation, and audience scope.
- Acceptance gates: Each view exposes the same accepted concept identity and traceable edges.
  Match expected neighborhoods and facet counts, handle cycles within the traversal budget, and
  reproduce bytes on replay. Verify that hidden inputs cannot appear through a derived edge,
  snippet, count, or query rank. Keep uncertain claims labeled in the review view.
- Documentation target: Add map and format docs under [current-state areas](current.md#areas).
```

## Implementation and decisions

- `project_knowledge_maps` builds topic, source, cross-source, and review views using the
  accepted identity grouping and the exact text references admitted in the passage catalog.
  It checks the snapshot, manifest, and profile pins. Incomplete groups and supersessions
  cannot introduce excluded members or replacement IDs. Conflicts are recomputed in scope.
- Facet counts come from accepted statements. The faceted index uses evidence of matching
  statements plus their endpoint and alignment evidence. The first implementation exposed a
  cache hazard when a filtered partition kept its broader input digest. Filtered partitions now
  derive their digest from the selected specs, and a regression test compares reuse with a full
  catalog rebuild.
- The standalone `kn-ontology.knowledge-map` version `1.0.0` schema is opt-in. Both export formats
  use stable local links, and JSON preserves full selectors, provenance, and review decisions.
  Neighborhoods have explicit hop, node, and edge budgets.

## Acceptance evidence

Status is accepted.

- `PYTHONHASHSEED=17 make project-knowledge-maps RUN_ID=20261211-maps-accepted` passed all seven
  checks in `$DATA_DIR/stage-2/20261211-maps-accepted/maps/report.json`. The run projected eight
  passages from two Markdown books and one plain-text source. It reopened every source-view
  reference at its exact span and retained the book citation.
- The same canonical detector appears in all four views, and the cross-source view retains
  two original member trails. The topic cycle terminates under the traversal budget. Moving
  its closing prerequisite to proposed removes it from the accepted view and preserves its
  review link. A separate model proposal and the resulting conflict stay labeled in review.
- Project counts were three instrument statements and one fieldwork statement. The instrument
  facet reduced searchable passages from eight to four. Narrow exports and lexical results
  matched an independent build without the withheld inputs. The broad control added two
  withheld hits to the probe query, with the excluded book ranking first. The narrower
  audience saw the admitted pulse book first and received no withheld text or alias hits.
- Reordered input and reuse from a wider passage catalog reproduced the scoped exports.
  `PYTHONHASHSEED=29 make project-knowledge-maps RUN_ID=20261211-maps-accepted-hash29` produced
  byte-identical JSON, Markdown, queries, and report across all three output variants.
- `make ci` passed with 312 tests and matched the v1.0.0 release baseline.
- `make quality` passed with 94.81% coverage, Markdown lint, and wheel and source builds.
  The first offline build could not resolve setuptools in the shared writable cache. A
  temporary writable cache seeded with the existing setuptools 84.2.1 archive allowed the
  full gate to run. The successful log is in the accepted run folder as `quality.log`.

## Handoff

- The plan count fell from 8 to 7 agent tasks, with no human-assisted tasks. The registry marks
  `corpus-index-and-maps` shipped and links the [knowledge map API](../current/knowledge-maps.md).
- Coverage profiles, the Ramble Session prototype, and optional graph retrieval research now
  link to the available projections. `stage-2-evaluate-coverage-profiles` is next in plan order.
