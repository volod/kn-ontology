# Knowledge maps

`kn_ontology.maps.project.project_knowledge_maps(snapshot, catalog, profile, statement_set)`
builds four linked views over a [passage catalog](passage-index.md) and a reviewed
[statement set](domain-profiles.md). It verifies that the catalog and its passages match the
supplied snapshot and artifact manifests, and that the statement set pins the supplied profile.
The returned `MapProjection` exposes these views and a scoped `PassageIndex`.

| View | Contents |
| --- | --- |
| `topic` | Canonical concepts, accepted profile relationships such as `prerequisite`, and accepted literal values |
| `source` | Sources, documents, nested sections, passages, and their links to concepts |
| `cross_source` | Canonical concepts and accepted alignments spanning source IDs, with each member's original evidence |
| `review` | Admitted statements and alignment proposals with their state and provenance, plus scoped conflicts |

The source view uses `parent` edges from child to parent, `mentions` edges for object evidence, and
`supports` edges for accepted statement evidence. A relationship keeps its profile property name,
qualifiers, and evidence. The review view displays decisions with their reviewer, time, and reason.
It shows a supersession when the replacement chain is also present. Conflicts are recomputed from
the visible statements and admitted identities.

## Audience scope and facets

Build a passage catalog for the intended audience before projecting maps. Each object needs at
least one evidence reference, and every reference of an object or statement must exactly match a
catalog passage selector. A statement also needs its endpoints. An alignment needs every member,
so a hidden member cannot contribute a group label, identity, review decision, or edge. Without an
admitted alignment, each visible member keeps its own object identity. Source titles or citations,
object labels, aliases, and review prose come from the producer and must be suitable for the
audience receiving them. References to subspans can be admitted by including those exact spans in
the catalog.

Supply `facets={"qualifier:project": ["instruments"]}` to select a profile-declared facet. Use
`property:<name>` for a statement's value and `qualifier:<name>` for a qualifier value. A property
value is the canonical object ID or the displayed literal, including its unit when present.
Selections match any requested value within a facet and all requested facets. An empty selection
for one key matches nothing. Counts report accepted statements satisfying the selection. The
review view also evaluates admitted proposed, rejected, and superseded rows against the selection.

The faceted source view and `projection.index.search(query)` use passages cited by matching
accepted claims and the evidence of their visible endpoint concepts and alignment members.
Without facets, search and the source view include every admitted catalog passage. The lexical
index applies the existing source and language filters and ranking rules. A filtered catalog
retains scoped completeness. Facet-filtered queries omit diagnostics whose affected passages could
not be assigned to the facet.

## Traversal and exports

Pass a concept or another local node ID to
`kn_ontology.maps.neighborhood.neighborhood(view, root, max_hops=2, max_nodes=25, max_edges=50)`.
Traversal follows both edge directions and visits nodes once in breadth-first order, ranking
ties by node kind, label, and logical record ID. It returns the visited nodes and the edges between
them ordered by their endpoints' ranks, kind, and relation, capped by the edge budget. A budget
therefore keeps nodes and edges by that declared rank, never by key value. Pass zero hops for
the root only or zero edges to return nodes alone.

`kn_ontology.maps.render.map_json(view)` and `map_markdown(view)` return ASCII bytes. JSON uses
the opt-in `kn-ontology.knowledge-map` version `2.0.0`
[schema](../../../schemas/kn-ontology.knowledge-map/2.0.0.schema.json). It includes the snapshot
ID, pinned profile, scoped completeness, nodes, edges, facets, and a local evidence table. Each
evidence row carries the exact revision, artifact digest, selector, passage ID, and source citation
when supplied. Node IDs are `node` [keys](product-core.md#content-keys) of a role and its logical
identifiers. Edge IDs are `edge` keys of a relation between two nodes, or of the one statement an
edge projects. A repeated node or edge key must repeat the same record. Use the
[evidence resolver](evidence-anchors.md) to open a cited span.

The same admitted concept has the same node ID across views. A statement edge keeps its link
when its review state changes. Markdown uses these IDs and the evidence reference IDs as
fragment links. Passage text is rendered inline in the source view. JSON retains the exact text.
Markdown statement edges show event and effective intervals and recording time when supplied.
The [Ramble Session pilot](ramble-session.md) shows dated review and project and status filters.

## Reviewed passage expansion

Create `kn_ontology.maps.retrieval.ReviewedExpansion(projection)` once and call
`search(query)` for up to ten `ReviewedPassageHit` rows. Each row carries an original
passage and its exact source reference. A graph hit also carries the seed passage ID,
root concept node ID, and node or edge ID that cited it in the topic view. Use the same
[evidence resolver](evidence-anchors.md) to open either kind of hit.

Expansion keeps the first six lexical hits. It uses concepts cited by the first two
lexical hits as seeds, up to two distinct concepts in lexical rank and node ID order.
For each seed, it collects node evidence in breadth-first order, then edge evidence in edge
ID order, with limits of two hops, 12 nodes, and 20 edges. It inserts up to four new exact
references and fills spare slots from the lexical results. Expansion reads the same
audience and facet scope as `projection.index`. Supply the intended scope at projection
time. Queries without a lexical seed return the lexical hits. The
[lexical index](passage-index.md#searching) also supports per-query source and language filters.

### Retrieval evaluation

`make measure-graph-evidence-retrieval RUN_ID=<run-id>` compares both methods on 129 passages
from 32 admitted synthetic sources. It freezes the configuration, scoped catalog and topic map
digests, and the query split with required reference IDs before searching. The run writes these
inputs, aggregate metrics, ranked citations, and paired query timings under
`$DATA_DIR/retrieval-eval/<run-id>/`. Supply a new or empty output directory.

Expansion met the adoption rule on six held-out questions. It lifted macro recall@10 from
77.8% to 91.7% and returned every required span for five questions, up from four. Two multi-hop
questions gained evidence through a reviewed path. One lost a required lexical citation when
a graph addition filled the last slot. Both methods resolved all 60 held-out citations.
Measured query p95 was 57 microseconds for lexical search and 74 microseconds with expansion.
The benchmark measures warm search on the synthetic fixture. The ordinary lexical search entry
point remains the default. See the
[task record](../records/0013-corpus-index-and-maps-stage-2-measure-graph-evidence-retrieval.md)
for the limits, setup costs, and per-query outcomes.

## Planted run

`make project-knowledge-maps RUN_ID=<run-id>` builds all views over two Markdown books and a
plain-text source. It checks original and reordered input, faceted projection, a cycle whose
closing edge changes review state, narrower audience input, and passage partition reuse. It also
checks that each citation opens the original span and that the review view preserves uncertainty.

The command writes JSON and Markdown per view, sample queries, and `report.json` under
`$DATA_DIR/maps/<run-id>/`. Use a new or empty output directory. The
[task record](../records/0012-corpus-index-and-maps-stage-2-project-knowledge-maps.md) holds the
acceptance evidence.
