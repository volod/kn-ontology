# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

The [initial release](records/0005-project-identity-publish-initial-release.md) is the baseline
for Stage 2A compatibility checks. Stage 2B builds snapshots, anchors, profiles, maps, and coverage
checks. Stage 2C validates those contracts in the two primary workflows and the structured and
media pilots. book-ocr already pins the library directly. KN Event Horizon and loc-lm-bench inherit
that dependency through book-ocr. Consumer rollouts and package-level acceptance live in their
own repositories. See the [release stages](../design/spec.md#release-stages).

## Agent Implementation Tasks

### Release compatibility and consumer bindings -- `release-compatibility`

#### stage-2-lock-release-compatibility

- Serves: `release-compatibility` -- [Release compatibility and consumer bindings](../design/spec.md#release-compatibility-and-consumer-bindings)
- Agent status: CLEAR
- Dependencies: The verified [initial release](records/0005-project-identity-publish-initial-release.md).
- User-visible outcome: A compatible library upgrade preserves the released book binding, and
  applications can adopt extended ontology records explicitly.
- Scope boundary: The public Python surface, default catalog, and record baselines owned by this
  library. Dependency pins, package adaptation, and application acceptance belong to the
  corresponding consumer.
- Data and artifact paths: `tests/`, `schemas/`, `src/kn_ontology/contracts/catalog.py`, and
  `$DATA_DIR/stage-2/<run-id>/compatibility/`.
- Execution path: Capture released catalog metadata, schema digests, and representative outputs
  using public APIs and producer-neutral fixtures. Make the baseline runnable in CI offline.
  Document how consumers coordinate a single library pin and use explicitly versioned extensions.
- Acceptance gates: A clean environment imports the released entry points. The original
  `FAMILIES` order and default export selection, five schema bytes, concept IDs, evidence
  locators, and deterministic fixture outputs match the release. A test detects a changed default
  catalog or schema digest. Wire the same checks into each follow-on contract change.
- Documentation target: [Evidence and contracts](current/product-core.md#evidence-and-contracts).

### Source citations in views -- `source-citation`

#### stage-2-carry-source-citations

- Serves: `source-citation` -- [Source citations in views](../design/spec.md#source-citations-in-views)
- Agent status: CLEAR
- Requires: `stage-2-lock-release-compatibility`
- Dependencies: book-ocr adopts the release: it passes its identity record's citation to the
  profiles and then promises the citation on every vault note again; that rollout and its
  package acceptance belong to book-ocr.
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

### Snapshot provenance and evidence anchors -- `snapshot-provenance`

#### stage-2-build-source-snapshots

- Serves: `snapshot-provenance` -- [Snapshot provenance and evidence anchors](../design/spec.md#snapshot-provenance-and-evidence-anchors)
- Agent status: CLEAR
- Requires: `stage-2-lock-release-compatibility`
- Dependencies: none.
- User-visible outcome: A producer can replay and compare immutable snapshots and open the
  evidence associated with each source revision.
- Scope boundary: Typed snapshot, manifest, and delta behavior with a local reference publisher.
  Leave persistence backends, source acquisition, and licensing policy to producers.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/snapshots/`.
- Execution path: Reuse the catalog and content-digest machinery. Build a pinned manifest and
  deterministic delta over planted publications. Exercise a complete and a partial update.
- Acceptance gates: Replay and reordered inputs reproduce manifest bytes. One edit creates one
  source revision and leaves the old artifact readable. A changed source citation alone is a
  metadata update and creates no revision. Explicit withdrawal and incomplete refresh
  behave differently. Test invalid digests, duplicate source keys, failure before publication,
  and retry. The new manifest is opt-in and the release compatibility gate passes alongside
  `make check-contracts`.
- Documentation target: Add a snapshot reference under [current-state areas](current.md#areas).

#### stage-2-resolve-evidence-anchors

- Serves: `snapshot-provenance` -- [Snapshot provenance and evidence anchors](../design/spec.md#snapshot-provenance-and-evidence-anchors)
- Agent status: CLEAR
- Requires: `stage-2-build-source-snapshots`
- Dependencies: none.
- User-visible outcome: A reader can open a source passage, recording interval, or structured field
  through one typed evidence interface bound to the correct revision.
- Scope boundary: Selector and resolver protocols for text, media time, and structured record keys.
  Consumers resolve and authorize their own artifacts. Existing text span semantics carry forward.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/anchors/`.
- Execution path: Reuse `EvidenceSource` for text. Define an additive selector contract and use
  in-memory adapters for transcript, frame-time, and record examples.
- Acceptance gates: Check exact passage, timebase conversion and interval, and structured key/field
  resolution. Test invalid ranges, stale versions, wrong digests, unknown selectors, inaccessible
  targets, and a retained historical reference. Failures produce diagnostics instead of evidence.
- Documentation target: Add selector and resolver docs under [current-state areas](current.md#areas).

### Domain profiles and qualified statements -- `domain-profiles`

#### stage-2-define-profiles-and-statements

- Serves: `domain-profiles` -- [Domain profiles and qualified statements](../design/spec.md#domain-profiles-and-qualified-statements)
- Agent status: CLEAR
- Requires: `stage-2-resolve-evidence-anchors`
- Dependencies: none.
- User-visible outcome: A producer can validate typed statements, review identity or assertion
  proposals, and preserve conflicting or superseded evidence for audit.
- Scope boundary: Declarative profile constraints, typed values and qualifiers, provenance, and
  review. Consumers keep domain vocabularies, physical schema, and action policies.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/profiles/`.
- Execution path: Extend the catalog and reuse taxonomy mappings and the review port. Test one
  transcript profile and one structured observation profile using the same validator.
- Acceptance gates: Refuse invalid types, units, and qualifier values. Keep homonyms apart. An
  accepted identity groups references while every member keeps its evidence. Report conflicts
  between exclusive values in overlapping scopes and preserve disjoint ones independently.
  Review, rejection, supersession, and replay preserve evidence and decision provenance.
- Documentation target: Add profiles and statement docs under [current-state areas](current.md#areas).

### Corpus indexing and knowledge maps -- `corpus-index-and-maps`

#### stage-2-index-source-passages

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: CLEAR
- Requires: `stage-2-resolve-evidence-anchors`
- Dependencies: none.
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

#### stage-2-project-knowledge-maps

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: CLEAR
- Requires: `stage-2-index-source-passages`, `stage-2-define-profiles-and-statements`
- Dependencies: none.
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

#### stage-2-measure-graph-evidence-retrieval (optional)

- Serves: `corpus-index-and-maps` -- [Corpus indexing and knowledge maps](../design/spec.md#corpus-indexing-and-knowledge-maps)
- Agent status: RUN NEEDED
- Research: yes
- Requires: `stage-2-project-knowledge-maps`
- Dependencies: A standalone, redistributable fixture with labeled single- and multi-hop evidence.
- User-visible outcome: Maintainers know when reviewed graph expansion helps readers get to the
  evidence within the same retrieval budget.
- Scope boundary: A standalone comparison of library passage retrieval and graph expansion.
  Consumer benchmarks own embeddings, rerankers, answer generation, and application defaults.
- Data and artifact paths: `$DATA_DIR/stage-2/<run-id>/retrieval-eval/` holds the frozen config,
  corpus digest, queries, metrics, and per-query citations.
- Execution path: Run lexical search and reviewed graph expansion at fixed `k=10` with the same
  passage budget. Freeze the held-out split, cost ceiling, and decision rule before scoring.
- Acceptance gates: Report recall@10, all required spans@10, citation validity, latency, and paired
  per-query results. Adoption needs a held-out evidence gain within the cost ceiling and no new
  invalid citations. A valid negative retains baseline retrieval and records why.
- Documentation target: [Current-state areas](current.md#areas) for adopted behavior or the
  [closed-research register](future-research.md) for a negative result.

### Knowledge coverage and gaps -- `knowledge-coverage`

#### stage-2-evaluate-coverage-profiles

- Serves: `knowledge-coverage` -- [Knowledge coverage and gaps](../design/spec.md#knowledge-coverage-and-gaps)
- Agent status: CLEAR
- Requires: `stage-2-project-knowledge-maps`
- Dependencies: none.
- User-visible outcome: A curator gets an explainable queue of missing, weak, disputed, or
  unresolved coverage items and can retain the reason for a verdict.
- Scope boundary: Scoped checks, comparable finding history, and deterministic triage. Producers
  choose the pinned scheme and write the questions, applicability rules, and evidence criteria.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/coverage/`.
- Execution path: Plant covered and missing expectations, conflicts, unrelated questions,
  ambiguous cross-source links, and an unreadable source. Compare two corpus snapshots.
- Acceptance gates: Every planted finding has the expected status, scope, reason, and evidence
  trail. Partial input and unknown identity stay distinct from a scoped absence. Findings disclose
  only admitted evidence and the supplied completeness state. A later verified source closes the
  expected gap while the original verdict remains auditable.
- Documentation target: Add coverage and review docs under [current-state areas](current.md#areas).

### Ramble Session knowledge spaces -- `ramble-knowledge-spaces`

#### stage-2-prototype-ramble-session-space

- Serves: `ramble-knowledge-spaces` -- [Ramble Session knowledge spaces](../design/spec.md#ramble-session-knowledge-spaces)
- Agent status: CLEAR
- Requires: `stage-2-project-knowledge-maps`
- Dependencies: none. Use synthetic transcript turns for the first pilot while the consumer
  defines its native transcript interface.
- User-visible outcome: A user can explore ideas, decisions, dissent, and unresolved questions
  across sessions and see the original speaker turns.
- Scope boundary: Reusable transcript fixture, profile, evidence and review paths, and map demo.
  Ramble Session owns recording, transcription, extraction, and long-running workflow.
- Data and artifact paths: `tests/`, `docs/`, and `$DATA_DIR/stage-2/<run-id>/ramble/`.
- Execution path: Supply two overlapping sessions, an explicit later decision, a conflicting idea,
  and a homonym. Review candidates and render topic, project, time, and status views.
- Acceptance gates: The planted questions about what changed and which evidence supports it are
  answerable from both the direct and filtered views. Resolve each citation to the correct turn.
  Retain dissent, unresolved questions, and superseded decisions. Keep label-only merges and
  uncited model suggestions out of the accepted view.
- Documentation target: Add a Ramble Session example under [current-state areas](current.md#areas).

### Nadra corpus organization -- `nadra-corpus-organization`

#### stage-2-pilot-nadra-books-and-texts

- Serves: `nadra-corpus-organization` -- [Nadra corpus organization](../design/spec.md#nadra-corpus-organization)
- Agent status: CLEAR
- Requires: `stage-2-evaluate-coverage-profiles`
- Dependencies: Two synthetic or openly reusable book publications and a short text with planted
  coverage changes and curator labels, prepared as part of the task.
- User-visible outcome: A curator can search a mixed corpus, navigate complementary knowledge
  maps, and triage why a concept or relationship needs follow-up.
- Scope boundary: An end-to-end library fixture and documented Nadra handoff. Nadra owns indexing
  jobs, corpus and review storage, access policy, and the user-facing workflow.
- Data and artifact paths: `tests/`, `docs/`, and `$DATA_DIR/stage-2/<run-id>/nadra/`.
- Execution path: Pin a small vocabulary and question list. Build the passage index and all map
  views, label the test corpus, and compare map-assisted question answering and gap triage with
  lexical search using the same questions and evidence budget. Measure indexing elapsed time and
  peak memory on a declared corpus size for a full build and a one-source update.
- Acceptance gates: Exact source citations, at least one verified cross-source path, and one
  planted gap that closes on update with unrelated findings unchanged. Withheld evidence never
  leaks through views or counts. Report precision, recall, and review actions at equal scope. Record
  the corpus size and update costs with a decision about which steps are worth offering by default.
- Documentation target: Add a Nadra example under [current-state areas](current.md#areas).

### Structured and media producer pilots -- `structured-and-media-pilots`

#### stage-2-pilot-ss-video-observations

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Requires: `stage-2-define-profiles-and-statements`
- Dependencies: A pinned, offline ss-video artifact format and a synthetic or openly reusable
  benign scene fixture. Cross-service publication would require the consumer's ss-common contract.
- User-visible outcome: An analyst can trace a verified timeline statement to its video interval.
- Scope boundary: A read-only semantic projection over archived observations. The existing
  ss-video verifier, track identity, event scheduling, and service contracts remain authoritative.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/ss-video/`.
- Execution path: Adapt a small verified scene relation plus an unresolved model proposal under
  a pinned timeline schema. Reference their intervals by source revision and stream timebase.
- Acceptance gates: Exact seek range and scoped track ID survive serialization and replay.
  Unverified proposals stay out of the verified view. Missing timebase, wrong stream or revision,
  and out-of-range intervals have distinct diagnostics. The source artifact digest stays intact.
- Documentation target: Add a media handoff under [current-state areas](current.md#areas).

#### stage-2-pilot-fl-op-plan-revisions

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Requires: `stage-2-define-profiles-and-statements`
- Dependencies: A pinned fl-op canonical snapshot and two plan revisions for a small synthetic
  civil construction or agricultural scenario.
- User-visible outcome: An analyst can explain which plan revision produced an assignment or
  constraint result and inspect the source record with units and valid time intact.
- Scope boundary: An offline, read-only explanation artifact. fl-op owns ODCS, solver decisions,
  and dispatch. Use an artifact exchange compatible with its Python 3.10 floor.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/fl-op/`.
- Execution path: Project a saved snapshot, plan revisions, and one planned versus observed
  example using structured anchors. Validate the artifact with the declared consumer environment.
- Acceptance gates: Resolve both revisions to the intended resource, condition, and record field.
  Check scenario isolation, typed units, and planned versus observed status. A unit mismatch or
  unknown record produces a diagnostic. Preserve the original producer artifact digests.
- Documentation target: Add a fleet artifact handoff under [current-state areas](current.md#areas).

#### stage-2-evaluate-arxiv-int-adapter (optional)

- Serves: `structured-and-media-pilots` -- [Structured and media producer pilots](../design/spec.md#structured-and-media-producer-pilots)
- Agent status: CLEAR
- Research: yes
- Requires: `stage-2-index-source-passages`, `stage-2-define-profiles-and-statements`
- Dependencies: A pinned, redistributable arxiv-int corpus artifact or a fixture from its public
  anchor and rendition contracts.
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

## Human-Assisted Tasks

No human-assisted tasks are open.
