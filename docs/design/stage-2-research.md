# Stage 2 repository and design research

The portfolio review covered the 28 public repositories returned by GitHub for `volod` on
2026-12-07. The named integrations were checked against repository documentation. The book-ocr,
KN Event Horizon, and loc-lm-bench details also draw on the available local checkouts at `9ef2ea6`,
`5872b57`, and `69d4498a` respectively. The reuse paths below describe prospective collaborations.
[Public repository inventory](https://github.com/volod?tab=repositories).

## Where to reuse the library

| Repository | Basis for reuse | First useful handoff and ownership |
| --- | --- | --- |
| [book-ocr](https://github.com/volod/book-ocr) | The current staging core is the origin of the standalone library. The [adoption task](https://github.com/volod/book-ocr/blob/main/docs/impl/plan.md#book-ocr-kn-ontology-adoption) already owns the switch. | Pin the initial release and compare all five ontology families, page anchors, vault output, and the knowledge package. book-ocr keeps OCR, page mapping, and packaging. |
| [KN Event Horizon](https://github.com/volod/kn-event-horizon) | The [book-source path](https://github.com/volod/kn-event-horizon/blob/main/docs/impl/current/book-sources.md) already verifies, stages, archives, and replays book packages. | Prove the released artifacts through the existing reader and its replay gate. Later reuse the revision and assertion semantics through an explicit mapping. KN keeps its evidence database, rights, and reviewed domain state. |
| [loc-lm-bench](https://github.com/volod/loc-lm-bench) | It has ontology drafts, reviewed ledgers, GraphRAG comparisons, and an ontology answer gate. [Graph construction design](https://github.com/volod/loc-lm-bench/blob/main/docs/design/graph-construction-methods.md). | Feed the existing evaluation lane portable, reviewed graph/evidence artifacts. Compare citations and evidence recall on fixed splits before changing a retrieval default. loc-lm-bench keeps scoring, retrieval, and its axiom gate. |
| [ss-video](https://github.com/volod/ss-video) | Its [4D scene design](https://github.com/volod/ss-video/blob/main/docs/design/spec.md#four-dimensional-video-scene-analysis) already models temporal relations, event timelines, and verification. | Project a verified offline observation and its source interval into a read-only view. Keep producer timebase, track scope, and verifier state. [ss-common](https://github.com/volod/ss-common) owns agreement on cross-service event contracts. |
| [fl-op](https://github.com/volod/fl-op) | Its [CLI and canonical planning model](https://github.com/volod/fl-op) already emit immutable snapshots and plan revisions from ODCS data. Its published runtime floor is Python 3.10. | Demonstrate evidence-linked plan explanations on a synthetic scenario through data files, with Python 3.12 for the library process and no fl-op interpreter floor change. Preserve solver inputs, output, and ownership. |
| [Ramble Session](https://github.com/volod/ramble-session) | Its portfolio description targets tacit expertise and ideas. The public README and specification are still the project template. | Use the requested tacit-knowledge workflow to design a new consumer integration. Start with transcript turns, hypotheses, decisions, dissent, and multidimensional review views. |
| [Nadra](https://github.com/volod/nadra) | Its [README](https://github.com/volod/nadra/blob/main/README.md) describes a foundation awaiting its domain design. | Use the requested first workflow to index mixed books and texts, create complementary maps, and triage evidence gaps against declared questions. Nadra owns the operator workflow. |
| [arxiv-int](https://github.com/volod/arxiv-int) | Its [specification](https://github.com/volod/arxiv-int/blob/main/docs/design/spec.md#source-and-evidence-identity) distinguishes archive occurrence, content identity, and extracted rendition, with shipped source-anchored corpus and lexical retrieval in its README. | Best additional pilot for large corpora. Bring a small archive fixture to the passage and evidence interface. Keep ingestion, PostgreSQL, ranking, native ODCS, and duplicate handling in arxiv-int. |
| [arxiv-go](https://github.com/volod/arxiv-go) | Its archive catalog already emits video descriptors and searchable CAD Markdown sidecars. | Reuse the files as producer inputs through arxiv-int or Nadra. A direct Python dependency would add a second runtime to its Go distribution. |

The self-supervised portfolio already has a semantic handoff through ss-video and an established
contract home in ss-common. Treat ss-fusion, ss-track, and ss-sens as producers of observations
or evaluation artifacts when a second use calls for them. Keep ss-control and ss-mlab on their
infrastructure and model paths. The GitHub inventory was enough to identify lower-priority discovery
leads. The liability examples (`kreditsicherungsrecht`, `titrisation`) and inventory deployment
(`vl-itree`) would need an actual public or synthetic domain corpus and a scoped operator question.
`fabric-of-space` still shows a template. The five `agent-*` templates, `clml`, `drau`, and `itrack`
provide no current evidence of a direct consumer workflow. This review used public inventory
metadata for screening and inspected documentation for the named integrations and the strongest
adjacent candidates. [Public repository inventory](https://github.com/volod?tab=repositories).

## Comparable systems and the design choices they support

| Reference | Reusable idea | Stage 2 decision |
| --- | --- | --- |
| [Palantir Foundry Ontology](https://www.palantir.com/docs/foundry/ontology/core-concepts) | Typed object/event, property, and link types give applications a shared vocabulary. Foundry action types have their own operational boundary. | Add declarative producer profiles, typed statements, and reviewed projections. Model decisions and observed outcomes as data. Keep edits and execution in consumer applications. |
| [Omni topics](https://docs.omni.co/modeling/topics) and [relationships](https://docs.omni.co/modeling/relationships) | Curated topics expose selected dimensions and relationships over a shared model. Omni is an analytics semantic-layer reference. | Expose named task-specific maps and facets over the same evidence snapshot. Build views on the caller's admitted source set. Keep warehouse joins and access enforcement in the host. |
| [TypeDB data model](https://typedb.com/docs/typeql-reference/data-model/) and [TerminusDB version control](https://terminusdb.com/docs/topics/version-control/) | TypeDB validates relation endpoints by role. TerminusDB provides immutable graph history and differences between revisions. | Validate only the endpoint roles and constraints the pilot profiles need. Start with portable snapshots and deterministic deltas so a producer can use its current storage. |
| [Wikibase data model](https://www.mediawiki.org/wiki/Wikibase/DataModel) and [W3C PROV-O](https://www.w3.org/TR/prov-o/) | Claims retain references and qualifiers. Provenance identifies artifacts, activities, and agents independently. | Preserve competing evidence and explicit review/supersession. Record source revisions and build provenance independently of the statement's effective time. |
| [W3C Web Annotation](https://www.w3.org/TR/annotation-model/), [SKOS](https://www.w3.org/TR/skos-reference/), and [SHACL](https://www.w3.org/TR/shacl/) | Selectors link to parts of source resources. SKOS covers vocabularies and their mappings. SHACL provides explicit RDF shape validation. | Use typed selectors and retain existing SKOS interchange. Start with local declarative profile checks. Revisit RDF shape export when a consumer needs validation outside Python and can verify a lossless projection. |
| [Microsoft GraphRAG indexing](https://microsoft.github.io/graphrag/index/overview/) and [query modes](https://microsoft.github.io/graphrag/query/overview/) | Source chunks, entity neighborhoods, and corpus-wide community reports answer different questions at different costs. | Implement lexical citations and reviewed neighborhoods first. Measure graph expansion against loc-lm-bench's baseline. Defer community summarization and embeddings to consumer experiments. |
| [Open-world knowledge base completeness survey](https://arxiv.org/abs/2305.05403) and [Open Research Knowledge Graph requirements](https://link.springer.com/article/10.1007/s00799-021-00306-x) | Completeness depends on the expected knowledge and the scope in which it is measured. | Evaluate coverage against versioned question or vocabulary profiles. Preserve unknowns and distinguish missing evidence from conflicts, source failures, and identity ambiguity. |

The first investment after the release is exact evidence interoperability. Both long-term users
need replayable sources, identity review, and complementary views. Ramble Session stresses changes
in ideas over time. Nadra stresses mixed-corpus indexing and whether coverage findings are worth
curator time. ss-video and fl-op test that the same evidence semantics work for media and structured
records. This ordering earns a reusable library surface before taking on new storage infrastructure.
See the [specification](spec.md#release-stages) and [acceptance tasks](../impl/plan.md).
