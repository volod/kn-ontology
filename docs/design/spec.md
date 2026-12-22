# kn-ontology Specification

## Purpose

A producer should be able to share the concepts, claims, and relationships its text supports
while letting a reader open the exact evidence. kn-ontology provides typed Python interfaces
for building those records, aligning them to SKOS schemes, and linking them across sources.

## Architecture

A producer supplies an `EvidenceSource` with an identity, language, Markdown text, document
roles, fragments, and unresolved spans. It can supply externally read glossary and index
claims. The library reads relationships and aliases in body text and decides what the
evidence supports. Optional page and note locators describe how to open the evidence.
Producers also supply page links, vault conventions, the review store, and a source citation
when they use those features. The library validates and publishes records through its own
contract catalog.

The library supports Python 3.12 or newer. Its direct runtime dependencies are pydantic,
rdflib, and PyYAML. Document ingestion, recognition, OWL reasoning, taxonomy editing, server
operation, and general data-contract tooling sit outside its scope.

## Reproducible environment

The environment is created from `pyproject.toml` and committed `uv.lock`. Local development and
GitHub Actions both call Make targets and use the same locked development extra. Tool caches follow
`DATA_DIR`; the shared environment helper chooses `UV_LINK_MODE=copy` only when uv's cache and the
checkout live on different filesystems.

Boundary: the skeleton controls Python dependencies and checks. It does not install system packages,
provision external services, or guarantee reproducibility for undeclared tools.

Evaluation: a fresh copy reaches `make bootstrap` and `make ci` without manual repair. A negative
result names the missing command, stale lock, unsupported interpreter, or failing gate rather than
silently changing the environment contract.

## Project identity

Use `kn-ontology` as the distribution name and `kn_ontology` as the typed import package.
A consumer pins a Git ref and uses the Python API. Make exposes local diagnostics and repository
checks.

Evaluation. The installed wheel reports its distribution and version and builds an ontology
from the packaged synthetic evidence source in a clean environment. Missing types, undeclared
dependencies, or an import that needs a producer fail the installation gate.

## Evidence-grounded ontology and candidates

Accept a concept, alias, or relationship when its cited source spans support it. Keep ambiguous,
tainted, or ungrounded claims available for review. Stable concept IDs derive from source
identity and concept keys. Candidate extraction provides typed term and entity suggestions with
resolved evidence. The ontology, candidate, taxonomy mapping, knowledge graph, and corpus graph
records have versioned JSON Schema contracts. Every span has a document ID, half-open character
range, role, and method. Page and note locators are optional and each kind occurs at most once.

Evaluation. Build the planted Markdown source and check concept labels, aliases, relationships,
unresolved proposals, and cited substrings. Schema validation must refuse invalid offsets and
unsupported locators. The first extraction must retain the five baseline schema files byte
for byte.

## Scheme interchange and verification

Load a reference scheme from the supported SKOS Turtle or CSV profile through a checksum-pinned
manifest. Carry scheme verification state through loading using the named SKOS
verification predicate. Export the native scheme in deterministic Turtle.

Evaluation. Load a planted CSV scheme and a planted Turtle scheme. A checksum mismatch or
conflicting verification state must fail. Compare repeated native exports and parse the result.

## Mapping proposals and review

Propose typed SKOS mapping kinds with method, score, and evidence. Apply acceptance or rejection
only from an explicitly recorded verdict through the producer's review store.

Evaluation. A pinned scheme yields expected mapping candidates, including changed evidence
identifying a new proposal. Reopening a saved review produces its verdict, and a duplicate
verdict must fail.

## Knowledge graph

The contract represents typed nodes and distinguishes asserted, structural, mention, and mapped
edges. The source term graph carries supported relationships and accepted mappings, preserving
their evidence. Producers can supply navigation edges through the graph contract.

Evaluation. Inspect the planted graph for evidence-backed edges, deterministic ordering, and
mapping admission. Incompatible edge kinds and endpoints must fail contract validation.

## Cross-source grouping

Group concepts through an accepted mapping to the same pinned reference or a recorded
cross-source decision. Preserve each member's source identity, note path, and evidence.

Evaluation. Two planted sources with the same label remain separate until acceptance or explicit
review establishes a shared group. Reordering the inputs must preserve the result.

## Markdown and Obsidian views

Render concept and review notes using the producer's vault conventions and evidence links.
Support the `core`, `tag-ontology`, `open-ontologies`, and `ontomark` profiles with mechanical
validation. Preserve existing content text, file names, and anchors.

Evaluation. Render each profile over planted text and validate the result. A damaged metadata
field or anchor must produce a finding.

## Source citations in views

A reader who meets a concept, taxonomy, or review note outside its vault cannot tell which
source it came from. This happens in a search result, an exported or merged note, or a
corpus-wide view. The notes name their source only by a producer slug, while the producer's own
notes beside them may already carry a citation: book-ocr's reading notes do, and its ontology
notes cannot, because profile validation refuses any property it does not expect.

A producer can supply a **source citation**: one non-empty line of text that a person reads as
a reference to one source revision. The producer composes it. book-ocr supplies its author-date
book citation; Ramble Session can supply a session's title, participants, and date. The citation
is display metadata. It never enters a concept ID, a stable key, an evidence locator, a mapping,
or a grouping decision. Two sources with equal citations stay distinct, and the five released
record families do not carry it.

When the producer supplies a citation, every note a profile renders from that source carries
`citation` and `extended_name` properties. That covers the concept, taxonomy, mapping-review,
class, entity, property, and review notes. The extended name is the note's title followed by
`In:` and the citation, the form book-ocr uses for a reading note without a page range. A
property query can then find every note of one source across vaults and note kinds. A note drawn
from several sources, such as a cross-source hub, carries a `citations` list in member order
instead. The native SKOS scheme gains `dcterms:bibliographicCitation`.

Profile validation expects exactly these properties. It reports a missing or differing citation,
and a citation on a vault whose producer supplied none, and it still refuses any undeclared
property. Without a citation, every rendered note, Turtle export, and validation finding matches
the released library byte for byte. A snapshot records the citation with each source revision. A
change to the citation alone is a metadata update in the delta: it re-renders the views and
changes no revision, ID, or evidence. Knowledge maps and coverage findings name a source by its
citation where one exists and by its logical source ID otherwise.

Boundary. kn-ontology does not identify sources, look up or check bibliographic data, or
translate a citation. Each producer owns its citation rules, when a citation changes, and who
may see it.

Evaluation. Render each of the four profiles over the planted source with and without a planted
citation. Without one, the outputs match the release baseline byte for byte. With one, every
note carries the citation and an extended name holding it, and the Turtle scheme parses and
names the citation. Concept IDs, records, and evidence equal those of the run without it.
Validation reports a changed, a missing, and an undeclared citation. Two sources with equal
citations stay separate in cross-source grouping. A valid negative result is a supported
profile whose published conventions an added property breaks. That profile then keeps the
citation in the note body and out of its properties.

## Lexicon cross-check

Report advisory near-misses and consistency flags from the source's own lexicon. Use any
confusion classes supplied by the producer. Preserve source text and evidence offsets.

Evaluation. Flag a planted near-miss with its evidence and report an acronym or symbol
inconsistency when the source supplies conflicting readings. Exact readings stay intact.

## Knowledge ordering for linear artifacts

Evaluate a reading order that respects accepted `broader` and `part-of` relations and identifies
links to the first eligible mention in each order. The synthetic evaluation preserves source text
and offsets and reports cycles, contradictory order, and ambiguous mentions. A public ordering
API or versioned output contract requires a separate specification decision.

Evaluation. Compare a relation-aware ordering with source order on fixtures with known
constraints and first mentions. A valid negative result is that constraints or ambiguous
mentions prevent a reproducible improvement without changing the source text or inventing links.

## Release compatibility and consumer bindings

The library supplies the text, SKOS, and review APIs with five default record families, and an
evidence and semantics layer that producers embed in their own workflows: snapshots, evidence
anchors, qualified statements, passages, maps, and coverage. kn-ontology owns validation,
provenance, and reproducible projections. Producers own extraction, source storage, review policy,
authorization, search and model runtimes, UI, and operational actions. Consumers can bring their
own storage without changing the meaning of exported records.

book-ocr depends directly on the library and owns complex-document processing, page mapping, and
knowledge package assembly. KN Event Horizon and loc-lm-bench receive the library through their
book-ocr dependency. Other repositories can use book-ocr the same way for complex documents.
Consumers that only read exported data can pin the supported artifact contracts.

Each release ships through the same Python distribution and is compared to the baseline of the
current major release. Within a major release, preserve public imports, call signatures, stable IDs
and locators for identical input, the ordered default `FAMILIES` binding that book-ocr composes
its catalog from, the default `schema_exports()` result, and the bytes of every published schema.
New record families join the opt-in extension catalog with their own versions. A major release
may remove or change any of these, and its release notes name each removal and migration. Publish
the Git ref, distribution version, supported record versions, and changes for each release.

Applications such as KN Event Horizon or Nadra can opt into richer profiles for typed objects,
scoped relationships, time qualifiers, review, and cross-source identity. The extended model can
take both book artifacts and other producer inputs, referencing the original evidence and retaining
its review state. Domain profiles and review policy belong to the application. An application that
imports the extended Python API directly uses the same resolved kn-ontology ref as book-ocr in a
shared environment. When book-ocr pins another exact ref, move that pin before installing both in
one environment, or exchange compatible records between separate environments.

Evaluation. Use producer-neutral fixtures to verify that the public imports, catalog selection,
schema bytes, deterministic IDs, locators, and outputs of the baseline survive a minor or patch
release. Run a fixture with both the default and extended interfaces and confirm that the extended
records retain source evidence and review state. A regression against the baseline blocks the
release until the behavior is restored or the change waits for the next major release.
Package-level replay, application scoring, and dependency rollouts are verified in the consuming
repositories.

## Keys, digests, and typed references

Consumers store, index, and join kn-ontology records in databases and lakes, and producers and
applications cite each other's records. Released digest-derived record identifiers keep either 64
or 256 hash bits, with several incompatible input encodings and textual prefixes. Concept,
relationship, and proposal IDs keep 64 bits, which risks collisions in a large corpus. Mapping,
statement, reference, revision, and snapshot IDs keep all 256 bits as 64 hexadecimal characters,
which makes keys and every index over them several times larger than needed. Hash keys also arrive
in random order. KN Event Horizon measured 3 to 10 times slower B-tree inserts for them than for
time-ordered keys, and Parquet key lookups that read every row group. Only some reference fields
check which kind of record they name. An identifier cannot change cheaply once consumers store it,
so release `3.0.0` fixes one scheme for the whole system.

The [identifier specification](identifiers.md) is normative and fixes every bit, byte, and
character. In summary:

- **Roles.** Each identifying value has one: content key, operation key, identity digest, opaque
  identifier (UUIDv7), archive identity, integrity digest, version digest, journal hash link,
  logical identifier, positional locator, or producer-native identifier.
- **Recipes.** Each kind has an immutable identity recipe with:
  - canonical member names mapped explicitly to stable field IDs;
  - one declared type per field;
  - normalizers that pin their Unicode data;
  - scoped or direct references;
  - an attribute policy.

  Code projects it explicitly, never by enumerating model or table fields.
- **Canonical key bytes.** Compact, key-sorted, ASCII-escaped JSON, validated in a fixed order. It
  has exact grammars for decimals, which are never rounded, large integers, instants, dates, sets,
  multisets, and references. Floats, disallowed nulls, lone surrogates, and NUL are refused;
  optional null object members are omitted.
- **Content key.** A 16-byte RFC 9562 version 8 UUID derived in two stages. `D` is the SHA-256 of
  the canonical bytes, and `H` is the SHA-256 of a `kn-key/v1` domain tag, the kind code, and `D`.
  A 12-bit kind code below `0x800` comes first. Layout P follows it with 110 bits of `H`. Layout T
  follows it with a 16-bit UTC day, equal to Iceberg's `day()` value, and then 94 bits of `H`.
  Layout T is for append-heavy kinds whose recipe already holds a retained, immutable identifying
  instant, and deriving it from `D` also needs that day.
- **Codecs.** The text form is `<label>-<32 lowercase hex>`, matched in full. File names, member
  paths, and IRIs are separate codecs built from it.
- **Registry.** Kind codes are assigned by range: kn-ontology `0x001` to `0x0FF`, book-ocr `0x100`
  to `0x1FF`, KN Event Horizon `0x200` to `0x3FF`. Each registry snapshot is a canonically
  serialized manifest with a SHA-256 digest that artifacts pin. A reader may use a verified
  compatible superset, and adding unrelated kinds re-keys nothing.
- **Conflicts.** Every reference field declares the kinds and scope it accepts. Every boundary that
  creates or deduplicates keys compares canonical identities, and treats different identities under
  one key as a conflict, never as a merge.
- **Meaning and history.** No decision, winner, grouping, or order of events depends on key values,
  directly or indirectly. A content revision and its occurrences in a named history are separate
  identities, validated for one root, one head, no forks, and compare-and-swap publication.
- **Storage.** Storage profiles fix the physical types in PostgreSQL, Iceberg, Parquet, Avro, Arrow,
  JSON Schema, and Elasticsearch. They also fix the portable byte order, the partitioning rules,
  and the atomic lake publication protocol.

Every record family moves to the scheme in `3.0.0`. kn-ontology keeps no records of earlier
releases and no consumer depends on reading them, so the release regenerates every family and
ships no migration tool, crosswalk, or historical reader. The owner made this decision during
`key-scheme-families` ([record 0022](../impl/records/0022-key-scheme-key-scheme-families.md)). A
producer that keeps historical records migrates them in its own repository under the
[migration rules](identifiers.md#migration). A saved review applies only to a target whose
identifying content is unchanged.

A source citation stays out of logical identity recipes. It may affect a manifest, snapshot, or
rendered artifact whose declared identifying content includes it. Stable physical evidence
coordinates and label-derived note names are kept where their inputs are unchanged. Keys of
references, anchors, and dependent records are re-derived when their identifying inputs change.
Entity note names that a profile derives from the entity key change, and the release notes list
every changed name.

Boundary. The scheme defines values and encodings, not an application's tables, indexes,
partitions, or retention. It is no signature or authentication scheme. Integrity digests, logical
identifiers, locators, and producer-native identifiers keep their form, and a source citation
never enters a key input.

Evaluation. The specification's release gates G1 to G4 pass for every kn-ontology registration:
- a machine check finds every identifier producer with a declared role and migration disposition;
- an independent second implementation reproduces every positive vector, including the
  [example vectors](identifiers.md#example-vectors), and gives the declared rejection category for
  every negative vector;
- planted conflicts never merge, overwrite, or redirect at any boundary;
- non-identifying edits and unrelated registry additions keep keys.

A coverage matrix maps every [corner case](identifiers.md#corner-cases) to its owning repository and
test, and every row owned here passes. Every record family of the planted sources uses the
scheme and repeats byte for byte. A saved review applies only to the exact target content it
decided, and no review outcome depends on a key value. A valid negative result is a record family
whose identifying content cannot be declared without producer state. That family keeps a
producer-native identifier, and the release notes name it.

## Snapshot provenance and evidence anchors

A maintainer needs to rerun an import, inspect what changed, or open evidence from an older view.
A snapshot records namespaced logical source IDs, immutable revisions, input completeness, artifact
digests, and the versions or digests of extractors, profiles, and review decisions that affected it.
Existing content-derived concept IDs remain revision-specific. Continuity across revisions uses
producer-supplied identity or recorded decisions. A changed source creates a new revision. An absent
source retires from a view only after explicit withdrawal or a declared complete comparable snapshot.
Snapshots and their deltas distinguish additions, updates, and withdrawals, preserve historical
evidence, and report partial inputs. A source's [citation](#source-citations-in-views) is
recorded with its revision; a change to the citation alone is a metadata update, not a new
revision. The previous snapshot stays readable after an interrupted build.

Text anchors retain half-open character spans and optional page or note locators. A versioned
reference can also select a transcript or media segment with an explicit timebase and half-open
interval, or a record with a stable producer key and optional field in a pinned structured artifact.
The reference identifies the source revision and selector kind. A producer resolves it and checks
the target digest, bounds, and any required audience policy. Invalid, stale, unresolved, and
inaccessible references return distinct outcomes to the resolving producer. Shared output uses only
the evidence the caller admits. A transcript assertion retains its exact text span even when a time
selector also opens the recording.

Evaluation. Reorder and replay inputs, update one source while retaining the old anchor, and test
withdrawal, partial input, an interrupted publication, and tampered evidence. Identical inputs must
reproduce the same artifact. Valid references resolve to the planted passage, interval, or record
field. Where a target lacks a stable ID, timebase, revision, or permitted access, retain the finding
in the diagnostic output and withhold it from published evidence.

## Domain profiles and qualified statements

Domain authors need to share the meaning and constraints of data without sharing a storage schema.
A versioned profile declares namespaced object and relation types, endpoint types, allowed literal
types, units, qualifier fields, and the facets available to a view. Start with a small set of
declarative checks such as allowed values, required qualifiers, and explicitly scoped cardinality.
Profiles reuse pinned SKOS terms where they apply. Preserve the distinction between a concept, a
mention or label, and a producer object with its own identity. Cross-source equivalence requires an
accepted mapping of the appropriate kind or explicit review. A shared label alone supplies a lead.

A statement links a subject and a typed object or literal to its evidence and producer provenance.
Support a review state and explicit supersession with provenance for decisions. Qualifiers can
scope a statement to a project, session, scenario, or effective-time interval. Source/event time,
recording time, and the time a statement is effective retain their separate meanings. Incompatible
values become conflict findings only when the profile declares them exclusive and their scopes and
effective intervals overlap. Source text, competing claims, and rejected proposals remain traceable
in their authorized review context.

Evaluation. Validate two producer profiles using the same API. Test incorrect endpoint types,
units, undeclared qualifiers, repeated labels, disjoint time scopes, and competing values. Only
explicit review promotes proposals. An unmappable value or unsafe cross-source match stays in a
reviewable diagnostic. Extend the shared profile surface when a second use demonstrates the need.

## Corpus indexing and knowledge maps

A reader needs to find a passage in a mixed book and text collection and browse concepts across it.
Build a deterministic passage catalog from ordered producer-supplied text with stable document and
section references, aliases, language, source completeness, and exact source anchors. Index approved
input with a reproducible lexical baseline and support filtering by language, source, and profile
facets. Query results expose why each hit matched and open the cited passage. The producer supplies
access-scoped input ahead of indexing, graph projection, ranking, and aggregation. Passage records
are partitionable by source revision so unchanged sources can be reused across imports. A projection
built from reused passages must match a clean rebuild over the same admitted inputs.

Publish complementary knowledge maps from the same snapshot. A topic and prerequisite map shows
accepted concept relationships. A source and evidence map shows books, sections, passages, and their
contributions. A cross-source map exposes reviewed alignments with the original member evidence.
Use stable per-view links, bounded traversal and stable ordering, and export deterministic JSON and
Markdown renderings. In a review view, proposals and conflicts display their state and provenance.
Producers choose any richer search backend, embedding model, and interactive presentation.

Evaluation. Freeze a mixed-language corpus with known aliases, distractors, multiple map facets,
and withheld sources. Check expected top lexical hits and evidence anchors, bounded and ordered
neighborhoods, stable output on replay, and absence of excluded sources in edges, counts,
and snippets. Evaluate optional graph expansion against the lexical baseline at the same passage
budget. Retain the baseline when it has comparable or better held-out evidence coverage or when
gains exceed the declared cost budget.

## Knowledge coverage and gaps

A curator needs to know which concept or question needs investigation and why. Compare a named
snapshot with a versioned coverage profile. A profile contains a pinned scheme or explicit
expected concepts, relations, or domain questions with applicability conditions and evidence
requirements. Each question declares a checkable criterion and a human-readable reason. Report
covered, missing in this corpus, weakly supported, conflicting, unresolved identity, unreadable
or missing input, and out of scope as distinguishable outcomes. A missing item in a complete scoped
index is a candidate for follow-up. Unknown inputs and corpus silence give no verdict on whether
the underlying fact exists. Graph isolation alone is an exploration hint.

Rank findings using declared relevance and evidence rules. Include the expectation, scope,
snapshot, rule and rationale, nearby references when available, and a suggested next review or
source acquisition step. A reviewer can verify, dismiss, or defer a finding. One adjudication keeps
its basis if a later snapshot changes the result. A finding uses only the current view's admitted
evidence and completeness declaration. Restricted source details stay in the producer's diagnostics.

Evaluation. Detect planted closed-scope gaps and conflicts, abstain on partial and unreadable
sources, and show a gap changing to covered after an accepted source revision. Compare flagged
items with a curator-labeled slice using precision, recall, and review effort. If the expectation
set or evaluation evidence is too weak for useful ranking, return an unranked diagnostic or abstain.

## Ramble Session knowledge spaces

Ramble Session needs to turn loosely structured ideas and tacit expertise into an ontology space
that can be navigated from several angles. Start with producer-supplied transcript or note turns
whose speaker, session, ordering, and optional timestamps resolve to the original material.
Represent ideas, hypotheses, decisions, and open questions as reviewable records. Preserve dissent,
alternative readings, and revisions across sessions. Allow a concept to appear in several views,
including topic, project, time, and status, while retaining its identity and evidence in each.
Model-extracted suggestions enter review through the same typed input and edit history. A
session's [citation](#source-citations-in-views) names it on every note drawn from it, and an
idea that spans sessions lists each session's citation. Renaming a session changes those notes
but not the idea's identity. Ramble Session owns recording, transcription, extraction calls,
operator workflow, the session citation, and access policy.

Evaluation. In two sessions about overlapping topics, filter by project and time, follow a revised
decision back to its turns, recover a dissenting claim, and leave a homonym and an unsupported
suggestion unresolved. A useful result shares concepts only where evidence and review support it.
When the source cannot support a decision or link, the pilot exposes the unanswered review item.

## Nadra corpus organization

Nadra's first workflow organizes unstructured books and texts into a navigable body of knowledge.
Consume book-ocr publications and producer-normalized text in a collection snapshot. A curator can
index and search source passages, follow the topic, evidence, and cross-source maps, and inspect a
prioritized coverage queue against a declared reference vocabulary or set of questions. Maps and
findings name each book by its book-ocr citation. Preserve unreadable regions and unsupported
claims as review context. Nadra owns orchestration, corpus
storage, rights and visibility, and how curators work through findings.

Evaluation. Replay a fixture containing two book publications and a supplementary text. Find a
definition and a cross-source link from a map, review a planted gap, and show that adding one
document closes only the expected gap. Withhold a source and verify that its relations and counts
stay outside the resulting view. Compare how many expected answers and gaps a curator can verify
using maps plus lexical search versus lexical search alone, under the same evidence and review
budget. Measure full versus changed-source rebuild cost on a declared corpus size. Keep the simpler
path where the maps or ranked gaps add no measured value.

## Structured and media producer pilots

ss-video needs a semantic view over its reviewed scene and event outputs that opens the exact
interval. Start with a benign archived clip and its supported observation and qualifiers. Keep
track identity and stream time scoped to the producing artifact. A model proposal remains distinct
from a verified observation. ss-video owns scene inference and verification, and ss-common owns
the ODCS boundary for events published across services.

fl-op needs to explain what a historical plan revision said about an order, resource, or constraint.
Project a small inland construction or agricultural scenario into read-only, evidence-linked
statements keyed to the canonical snapshot and plan revision. Preserve units, effective time, and
the difference between planned and observed outcomes. fl-op owns the canonical ODCS model, solver,
and dispatch. The artifact interface lets older supported Python environments read exported data.

Evaluation. Replay one archived clip and two recorded fleet revisions through producer-side
adapters with the same library API. Confirm exact timestamp and record resolution, refusal of
unverified video admissions, scenario isolation, and the integrity of original producer outputs.
A missing timebase, qualifier, or compatible input contract blocks the affected projection only.
arxiv-int can expose archived passages through the passage and lineage interface. An export
retains archive occurrence and content and rendition identity. Each exported citation names the
extraction it was cut from, because arxiv-int's chunk IDs derive from content alone.

## Capability Registry

Every capability appears once. A planned capability has a task, and a shipped capability links
to its current implementation. Registry order determines scheduling priority.

| # | Capability | Status | How it is evaluated | Implementation |
| --- | --- | --- | --- | --- |
| 1 | `reproducible-environment` | shipped | A fresh locked environment passes CI | [Development guide](../guide/development.md) |
| 2 | `project-identity` | shipped | Distribution build, import and installed smoke | [Library interface](../impl/current/product-core.md) |
| 3 | `documentation-integrity` | shipped | Links, plan, and closed-research integrity on repository and fixtures | [Documentation checks](../guide/development.md#documentation-checks) |
| 4 | `evidence-grounded-ontology` | shipped | Planted concepts, aliases, relationships, candidates, and byte-identical schemas | [Evidence and contracts](../impl/current/product-core.md#evidence-and-contracts) |
| 5 | `scheme-interchange` | shipped | Checksum-pinned CSV and SKOS input, verification and deterministic Turtle | [Schemes and graphs](../impl/current/product-core.md#schemes-and-graphs) |
| 6 | `mapping-review` | shipped | Source evidence in proposals, persisted verdicts and duplicate refusal | [Schemes and graphs](../impl/current/product-core.md#schemes-and-graphs) |
| 7 | `knowledge-graph` | shipped | Evidence-backed edge types and endpoint validation | [Schemes and graphs](../impl/current/product-core.md#schemes-and-graphs) |
| 8 | `cross-source-grouping` | shipped | Accepted mappings or explicit decisions group two planted sources | [Cross-source grouping](../impl/current/product-core.md#cross-source-grouping) |
| 9 | `markdown-obsidian-views` | shipped | Four rendered profiles and validation against unchanged source links | [Views and lexicon](../impl/current/product-core.md#views-and-lexicon) |
| 10 | `lexicon-cross-check` | shipped | Source-backed near-miss and consistency findings | [Views and lexicon](../impl/current/product-core.md#views-and-lexicon) |
| 11 | `linear-knowledge-ordering` | shipped | Compare ordering constraints and first mentions on synthetic fixtures | [Synthetic ordering evaluation](../impl/current/linear-knowledge-ordering.md) |
| 12 | `release-compatibility` | shipped | Pinned surface, default and extension catalogs, schema bytes, and source outputs of the current major release | [Release compatibility](../impl/current/product-core.md#release-compatibility) |
| 13 | `source-citation` | shipped | A planted citation on every profile note and the SKOS scheme, a refused mismatch, and unchanged default outputs | [Source citations](../impl/current/product-core.md#source-citations) |
| 14 | `snapshot-provenance` | shipped | Deterministic replay, revision history, and exact evidence resolution | [Source snapshots](../impl/current/source-snapshots.md) and [evidence anchors](../impl/current/evidence-anchors.md) |
| 15 | `domain-profiles` | shipped | Shared validation, typed statements, scoped conflicts, and review | [Domain profiles](../impl/current/domain-profiles.md) |
| 16 | `corpus-index-and-maps` | shipped | Lexical citations, scoped views, stable map exports, and opt-in reviewed expansion | [Passage index](../impl/current/passage-index.md), [knowledge maps](../impl/current/knowledge-maps.md) |
| 17 | `knowledge-coverage` | shipped | Planted gaps, explicit unknowns, and curator-labeled evaluation | [Coverage profiles](../impl/current/coverage-profiles.md) |
| 18 | `ramble-knowledge-spaces` | shipped | Review and filter evidence-backed ideas across two synthetic sessions | [Ramble Session pilot](../impl/current/ramble-session.md) |
| 19 | `nadra-corpus-organization` | shipped | Index a mixed corpus, traverse maps, and measure gap triage | [Nadra books and texts pilot](../impl/current/nadra.md) |
| 20 | `structured-and-media-pilots` | shipped | Replay timestamped and structured artifacts from two producer domains | [ss-video observation pilot](../impl/current/ss-video.md), [fl-op plan revision pilot](../impl/current/fl-op.md), [arxiv-int interchange trial](../impl/current/arxiv-int.md) |
| 21 | `key-scheme` | shipped | Release gates G1 to G4: identifier inventory, independent reproduction of every vector, planted conflicts refused at every boundary, and keys kept under non-identifying change; every record family on the scheme and regenerated without migration | [Content keys](../impl/current/product-core.md#content-keys) and [identifier coverage](../impl/current/identifier-coverage.md) |

## Documentation and planning integrity

`AGENTS.md` defines contributor policy. The specification owns product promises, the plan owns
remaining work, and current pages describe available behavior. Task records preserve the work
contract and acceptance evidence after a task leaves the plan.

The closed-research register, `docs/impl/future-research.md`, owns research questions that were
investigated to a decision and then stopped. Each section is headed by the task id the question
carried in the plan and gives the question, the answer with links to its evidence, a reopening
condition, and the directions not to re-run. A reopening condition states what must become true,
such as a measured threshold or a change in available inputs, rather than further effort. When
reopening waits on an authorization or input, an open plan task can own that path and the section
names it. The register is not a backlog, a changelog, or a second copy of the evidence: open work
stays in the plan, available behavior in current pages, and measurements in task records.

An optional `Requires` field declares open task prerequisites across either lane. Plan summaries
skip tasks waiting on these prerequisites and rank the remaining tasks by required status, then
registry and document order. Contributors verify external or manual prerequisites from the task.

Boundary. The checks establish structural agreement. Product value, the strength of acceptance
criteria, completion evidence, and external prerequisites require contributor judgment. The
register check sees section headings, parts, and task references. Whether a reopening condition is
a number or a change in the world, and whether a direction is closed by measurement rather than by
budget, stay reviewer judgment. The register is history by design, so the plan's forward-language
check does not apply to it.

Evaluation. Fixtures exercise broken links, unknown capabilities, missing fields, wrong lanes,
invalid order, unknown and cyclic prerequisites, and scheduling across lanes. A malformed plan
fails with actionable diagnostics and the summary withholds scheduling suggestions. A valid plan
can report that every task in a lane is waiting. Register fixtures reject malformed headings,
closed questions that are still open tasks, missing or empty parts, and reopening tasks that are
not open. An empty register and a complete register pass. A research task that closes negative
meets its gate when its record holds the evidence and its register section states what would
reopen the question.

## Extending This Specification

A capability gap is a product discovery, not an automatic refusal and not permission for silent
scope growth. Use this lifecycle in order:

1. State the problem in operator or domain terms.
2. Amend the owning section of this specification, including what the capability does not do.
3. Declare the measurement, acceptance signal, and valid negative result before implementation.
4. Add a `planned` registry row with that evaluation.
5. Put tasks under the capability in the implementation line; every task declares `Serves`.
6. Build and evaluate, document available behavior under current state, remove finished plan scope,
   and change the registry row to `shipped` with its implementation link. Follow the
   [completion workflow](../guide/planning-workflow.md#completion-transition) for the evidence and
   dependency handoff.

When implementation reveals that an existing capability has the wrong boundary, update its section
instead of creating an implementation workaround that the specification cannot explain.

## Specification and plan integrity

The registry and [implementation plan](../impl/plan.md) are two views of one product. The executable
contract requires:

- every task serves a registered capability and sits in its capability group;
- every capability declares an evaluation;
- every planned capability has at least one open task;
- every shipped capability links to its current-state documentation, or to the contributor guide
  when the template provides it;
- groups follow registry order in each task lane;
- every task declares the required outcome, boundary, execution, and acceptance fields;
- lane statuses match whether an agent can finish independently or a human action gates acceptance;
- required tasks precede optional refinements within a capability;
- explicit task prerequisites identify open tasks, form no cycles, and keep required work
  independent of optional refinements;
- every closed-research section names a task that is no longer open, carries its four parts in
  order, and names only open tasks as reopening paths.

The check is structural by design. Product priority changes are made by editing the registry order,
not by adding heuristics to the checker.
