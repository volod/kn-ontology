# 0002 -- import-ontology-core

## Work contract

Bring the isolated ontology core, catalog, and five schemas into the standalone library.
Keep record, rendering, and graph behavior stable. Port independent assertions to synthetic
Markdown while keeping producer-specific assertions with their adapter. Verify CI and an
installation that can build an ontology in isolation. The parent extraction task also requires
CI on a pushed commit and an installation from that commit.

## Implementation and decisions

The provenance for the transferred files is book-ocr revision
`9ef2ea611d25172e3b14adc44c58c5271ec11ad1`, under `src/book_ocr/knowledge/core/`. The original
history remains in the source repository. The destination keeps its template history and
receives an import-path migration. Existing model names, serialized metadata names, vocabulary
identifiers, and schema bytes preserve compatibility for consumers.

The public `kn_ontology.testing` fixtures exercise glossary claims, accepted and proposed
relationships, aliases, an advisory near-miss, a pinned reference, and a second source.
Production modules import no producer. Runtime requirements are pydantic, rdflib, and PyYAML.

| Source test and assertions | Destination |
| --- | --- |
| `tests/knowledge/core/contracts/test_evidence.py`: locator combinations, document-only evidence, and invalid evidence refusals | `tests/contracts/test_evidence.py` |
| `tests/knowledge/core/candidates/test_readers.py`: list symbols and units, unresolved and fragmented evidence, and exact text after normalization | `tests/candidates/test_readers.py` |
| `tests/knowledge/core/candidates/test_readers.py::test_inverted_index_names_are_excluded_with_their_claims`: personal-name exclusion, accepted headings, and absence of aliases | Stays with the printed-index adapter in the source repository |
| `tests/knowledge/core/taxonomy/test_match.py`: normalized match, acronym provenance, evidence-sensitive mapping ID and unchanged unrelated ID | `tests/taxonomy/test_match.py` |

## Acceptance evidence

Local implementation is ready for review. `make ci` passed on Python 3.12.16 with 82 tests, and
`make lint-md`, `make doctor`, `make run`, and `make build` passed. The generated and transferred
versions of all five schemas match the source exports byte for byte. The source repository's
original core and record migration tests also passed (17 tests).
A clean Python 3.12.16 environment installed the built wheel with only the three declared
direct runtime dependencies. The installed modules built the planted ontology and scheme
mappings without the producer or the test framework.

The 90% coverage floor remains in place. `make coverage` measured 80.50% with branch measurement
enabled. The [standalone coverage task record](0003-evidence-grounded-ontology-standalone-release-coverage.md)
records the subsequent release preparation.

## Handoff

The destination plan has three tasks (two agent, one human) after personalization and intake:
standalone coverage, optional knowledge-ordering research, and the owner-gated first release.
Pushed CI and Git-ref installation evidence are pending in `publish-initial-release` and in the
parent extraction record.
