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
Producers also supply page links, vault conventions, and the review store when they use
those features. The library validates and publishes records through its own contract catalog.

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
