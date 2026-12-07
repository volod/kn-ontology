# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

The [release stages](../design/spec.md#release-stages) begin with the existing publish task.
Stage 2A covers the three text interoperability tasks. Stage 2B builds snapshots, anchors,
profiles, maps, and coverage checks. Stage 2C validates those contracts in the two primary
workflows and the structured and media pilots. The shared work and the text integrations can
proceed independently once their prerequisites clear. These tasks own library interfaces,
fixtures, and handoffs. Integration deployment belongs in the consuming repositories.

## Agent Implementation Tasks

### Text producer interoperability -- `text-producer-interoperability`

#### stage-2-book-ocr-release-parity

- Serves: `text-producer-interoperability` -- [Text producer interoperability](../design/spec.md#text-producer-interoperability)
- Agent status: CLEAR
- Requires: `publish-initial-release`
- Dependencies: The published pin and the baseline fixture from the
  [book-ocr adoption task](https://github.com/volod/book-ocr/blob/main/docs/impl/plan.md#book-ocr-kn-ontology-adoption).
- User-visible outcome: A known book publication is reproducible using the standalone pin.
- Scope boundary: Library compatibility and a consumer fixture handoff. The adapter switch,
  transitive pin, and book-specific quality checks belong in book-ocr.
- Data and artifact paths: `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/book-ocr/`.
- Execution path: Run the book-ocr fixture through the released library and compare schema exports,
  ontology members, and the package digest against the post-migration baseline. Record both refs.
- Acceptance gates: The five baseline contracts remain byte-identical. Deterministic ontology
  outputs, page/note anchors, and vault outputs match. Account for any package metadata fields that
  explicitly report the installed version. Preserve drift evidence if parity fails.
- Documentation target: [Library interface](current/product-core.md#evidence-and-contracts).

#### stage-2-kn-event-horizon-replay

- Serves: `text-producer-interoperability` -- [Text producer interoperability](../design/spec.md#text-producer-interoperability)
- Agent status: CLEAR
- Requires: `stage-2-book-ocr-release-parity`
- Dependencies: A pinned KN Event Horizon revision and its synthetic package fixture. Use its
  disposable PostgreSQL integration harness for replay.
- User-visible outcome: A book package from the released core can be imported and replayed with
  the same citations, evidence IDs, and review candidates.
- Scope boundary: Existing package, manifest, and archive paths. KN Event Horizon owns reader
  migration, database writes, and source rights decisions.
- Data and artifact paths: `tests/` for shared checks and `$DATA_DIR/stage-2/<run-id>/kn-replay/`.
- Execution path: Exercise staged import, source run, and replay using the consumer's
  `tests/books/test_archive_load.py` harness. Compare outputs and try a bad digest and denied export.
- Acceptance gates: Replay reproduces evidence IDs, page/span references, and proposal keys.
  The reader refuses unsupported schema digests and inaccessible material stays outside exported
  results where export exists. Record any remaining consumer gate with the failing artifact.
- Documentation target: [Library interface](current/product-core.md#evidence-and-contracts).

#### stage-2-loc-lm-bench-citations

- Serves: `text-producer-interoperability` -- [Text producer interoperability](../design/spec.md#text-producer-interoperability)
- Agent status: CLEAR
- Requires: `stage-2-book-ocr-release-parity`
- Dependencies: A pinned loc-lm-bench revision and a permitted held-out citation fixture.
- User-visible outcome: A benchmark can compare results using reviewed library graph records and
  recover the exact evidence that its gold items refer to.
- Scope boundary: Artifact read, identity mapping, and citation validation. Keep retrieval,
  scoring, axiom rules, and gold data in loc-lm-bench.
- Data and artifact paths: `tests/` and `$DATA_DIR/stage-2/<run-id>/bench-citations/`.
- Execution path: Feed a reviewed graph artifact through a consumer loader or its fixture
  harness. Map canonical source, document, and span IDs to the original retrieval chunks.
- Acceptance gates: Resolve every planted citation to its exact span, including a multi-hop case.
  Exclude unreviewed claims from accepted graph and scoring paths. Diagnose stale and ambiguous
  links without changing the gold ledger or ranking baseline.
- Documentation target: [Library interface](current/product-core.md#schemes-and-graphs).

### Snapshot provenance and evidence anchors -- `snapshot-provenance`

#### stage-2-build-source-snapshots

- Serves: `snapshot-provenance` -- [Snapshot provenance and evidence anchors](../design/spec.md#snapshot-provenance-and-evidence-anchors)
- Agent status: CLEAR
- Requires: `publish-initial-release`
- Dependencies: none.
- User-visible outcome: A producer can replay and compare immutable snapshots and open the
  evidence associated with each source revision.
- Scope boundary: Typed snapshot, manifest, and delta behavior with a local reference publisher.
  Leave persistence backends, source acquisition, and licensing policy to producers.
- Data and artifact paths: `src/kn_ontology/`, `tests/`, `schemas/`, and `$DATA_DIR/stage-2/<run-id>/snapshots/`.
- Execution path: Reuse the catalog and content-digest machinery. Build a pinned manifest and
  deterministic delta over planted publications. Exercise a complete and a partial update.
- Acceptance gates: Replay and reordered inputs reproduce manifest bytes. One edit creates one
  source revision and leaves the old artifact readable. Explicit withdrawal and incomplete refresh
  behave differently. Test invalid digests, duplicate source keys, failure before publication,
  and retry. `make check-contracts` verifies compatibility with the five initial schemas.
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
- Requires: `stage-2-project-knowledge-maps`, `stage-2-loc-lm-bench-citations`
- Dependencies: A pinned, authorized benchmark set with verified single- and multi-hop evidence.
- User-visible outcome: Maintainers know when reviewed graph expansion helps readers get to the
  evidence within the same retrieval budget.
- Scope boundary: Evidence retrieval comparison using loc-lm-bench. Consumer experiments own any
  embeddings, rerankers, answer generation, or default changes.
- Data and artifact paths: `$DATA_DIR/stage-2/<run-id>/retrieval-eval/` holds the frozen config,
  corpus digest, queries, metrics, and per-query citations.
- Execution path: Use the consumer's existing comparison harness at fixed `k=10` and the same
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
- Requires: `stage-2-book-ocr-release-parity`, `stage-2-evaluate-coverage-profiles`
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

### Project identity -- `project-identity`

#### publish-initial-release

Prepare the first pinned Git release so consumers can depend on the extracted library.

- Serves: `project-identity` -- [Project identity](../design/spec.md#project-identity)
- Agent status: HUMAN-GATED
- Dependencies: The owner chooses the version, authorizes the commit and push, and publishes
  the Git release. Use the [standalone quality gate](current/product-core.md#verification)
  for release preparation.
- User-visible outcome: A consumer can install `kn-ontology` by its pinned release ref.
- Scope boundary: Verify and publish the existing standalone package on GitHub with its current
  public API and five schema families. Stage 2 interfaces and consumer pilots follow the release.
- Data and artifact paths: `pyproject.toml`, `uv.lock`, release ref, and a task record.
- Execution path: Verify CI on the pushed commit. Install the exact Git ref into a clean
  environment and build a planted ontology using the public fixture.
- Acceptance gates: Green GitHub CI on the release commit, a published Git ref, and a successful
  runtime-only install and fixture smoke using that ref.
- Documentation target: [Library interface](current/product-core.md).
