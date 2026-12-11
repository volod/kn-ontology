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
Traversal follows both edge directions and visits nodes once in breadth-first order, breaking
ties by node ID. It returns the visited nodes and edges between them in edge ID order, capped by
the edge budget. Pass zero hops for the root only or zero edges to return nodes alone.

`kn_ontology.maps.render.map_json(view)` and `map_markdown(view)` return ASCII bytes. JSON uses
the opt-in `kn-ontology.knowledge-map` version `1.0.0`
[schema](../../../schemas/kn-ontology.knowledge-map/1.0.0.schema.json). It includes the snapshot
ID, pinned profile, scoped completeness, nodes, edges, facets, and a local evidence table. Each
evidence row carries the exact revision, artifact digest, selector, passage ID, and source citation
when supplied. Use the [evidence resolver](evidence-anchors.md) to open a cited span.

The same admitted concept has the same node ID across views. A statement edge keeps its link
when its review state changes. Markdown uses these IDs and the evidence reference IDs as
fragment links. Passage text is rendered inline in the source view. JSON retains the exact text.

## Planted run

`make project-knowledge-maps RUN_ID=<run-id>` builds all views over two Markdown books and a
plain-text source. It checks original and reordered input, faceted projection, a cycle whose
closing edge changes review state, narrower audience input, and passage partition reuse. It also
checks that each citation opens the original span and that the review view preserves uncertainty.

The command writes JSON and Markdown per view, sample queries, and `report.json` under
`$DATA_DIR/stage-2/<run-id>/maps/`. Use a new or empty output directory. The
[task record](../records/0012-corpus-index-and-maps-stage-2-project-knowledge-maps.md) holds the
acceptance evidence.
