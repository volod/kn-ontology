# Release Notes

Each release names its Git tag, distribution version, and the record families it supports. Install
a release by pinning its tag in the Git URL shown in the [README](../README.md#install-and-try).

## 2.0.0

Git tag `v2.0.0`, distribution `2.0.0`. Requires Python 3.12 or newer. The runtime dependencies are
unchanged: pydantic, PyYAML, and rdflib.

### Breaking changes

- `kn_ontology.contracts.KN_ONTOLOGY_VERSION` is removed. Read the installed version from
  `kn_ontology.project_info().version`.
- The `v1.0.0` compatibility baseline is retired, so later releases no longer promise `0.1.0`
  behavior. The new [release baseline](../tests/compatibility/release-v2.0.0.json) pins the 2.0.0
  public surface, the default and extension catalogs, every schema, and the planted outputs.
  Releases within 2.x keep them.

### Upgrading from 0.1.0

Checked against the retired `v1.0.0` baseline, the only difference is the removed version
constant. Every other import, the ordered five-family `FAMILIES` binding, the default
`schema_exports()` selection, the bytes of the five `1.0.0` schemas, concept IDs, locators, and
rendered outputs are unchanged. book-ocr uses none of the removed names. Move its pin to
`v2.0.0` first: KN Event Horizon and loc-lm-bench resolve kn-ontology through book-ocr, and an
application that imports the new APIs in the same environment needs the same ref. New records are
opt-in through `EXTENSION_FAMILIES`, for example `schema_exports(FAMILIES + EXTENSION_FAMILIES)`.

### Record families

All nine extension families are version `1.0.0`, with schemas committed under `schemas/`.

| Family | Holds |
| --- | --- |
| `kn-ontology.source-snapshot` | Immutable source revisions, artifact digests, provenance, and changes |
| `kn-ontology.evidence-anchors` | Admitted evidence that text, media, and record references resolved to |
| `kn-ontology.domain-profile` | A producer's object, property, and qualifier types and constraints |
| `kn-ontology.statements` | Typed, qualified statements with evidence, review, identities, and conflicts |
| `kn-ontology.passage-catalog` | Admitted passages with original text, aliases, and evidence references |
| `kn-ontology.knowledge-map` | Scoped graph projections with evidence links, facet counts, and review history |
| `kn-ontology.coverage-profile` | Scoped coverage expectations |
| `kn-ontology.coverage-report` | Evidence and findings of one coverage evaluation |
| `kn-ontology.coverage-review` | An adjudication pinned to the original coverage finding |

### New interfaces

- **Source citations.** Views, SKOS Turtle, corpus publications, and vault validation accept an
  optional one-line source citation. Leaving it out renders every output as before.
  [Source citations](impl/current/product-core.md#source-citations).
- **Source snapshots.** `snapshot.build` records replayable source revisions and their changes.
  `snapshot.publish.LocalSnapshotPublisher` stores them by digest.
  [Source snapshots](impl/current/source-snapshots.md).
- **Evidence anchors.** `anchors.resolve.EvidenceResolver` opens a text span, a media interval, or a
  record field of a recorded revision, or returns a diagnostic.
  `anchors.selectors.json_records` and `json_lines_records` read keyed producer records.
  [Evidence anchors](impl/current/evidence-anchors.md).
- **Domain profiles and statements.** `profiles` validates typed, qualified statements against a
  versioned profile and applies review decisions, identities, and conflicts.
  [Domain profiles](impl/current/domain-profiles.md).
- **Passage index.** `passages.build` builds a scoped passage catalog and `passages.search` searches
  it lexically. Each hit opens its exact source span.
  [Passage index](impl/current/passage-index.md).
- **Knowledge maps.** `maps` projects topic, source, cross-source, and review views with facets
  and an opt-in reviewed passage expansion. [Knowledge maps](impl/current/knowledge-maps.md).
- **Coverage.** `coverage` checks scoped evidence against declared expectations and keeps curator
  decisions across snapshots. [Coverage profiles](impl/current/coverage-profiles.md).

`kn_ontology.testing` gains synthetic fixtures for each interface.

### Producer pilots and tooling

Repository runs replay offline fixtures for Ramble Session, Nadra, ss-video, fl-op, and arxiv-int.
They exercise the interfaces end to end and stay outside the consumer API. The
[development guide](guide/development.md#installed-library) lists every run. Each run writes to
`$DATA_DIR/<method>/<run-id>/` and exits nonzero when a check fails. `make help` groups the
targets by section, and `make capture-release REF=<tag>` and `make capture-release-candidate`
capture compatibility baselines.

## 0.1.0

Git tag `v1.0.0`, distribution `0.1.0`. The initial standalone library: evidence-grounded
ontology assembly and typed candidates, checksum-pinned SKOS and CSV scheme interchange,
evidence-scoped mapping review, the evidenced knowledge graph, cross-source grouping, Markdown and
Obsidian views in four profiles, and the lexicon cross-check. It publishes five record families at
version `1.0.0`: ontology, term candidates, taxonomy mappings, knowledge graph, and corpus graph.
