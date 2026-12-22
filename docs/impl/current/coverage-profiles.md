# Coverage profiles

A coverage profile tests a curator's expectations against one audience's admitted evidence.
A missing finding applies to that snapshot and scope. Use the finding's suggested next step
to check evidence, review an identity or conflict, or acquire another source.

## Inputs and evaluation

Create a versioned `contracts.coverage.CoverageProfile` with the pinned domain profile reference
and explicit expectations. Each expectation has a stable ID, a human-readable question and
rationale, a criterion, optional required scope tags, and nonnegative relevance. Criteria can
refer to objects and reviewed identities grounded in a domain profile's pinned schemes.

| Criterion | Evidence that satisfies the check |
| --- | --- |
| `concept` | Admitted evidence for the named producer object ID |
| `relation` | An accepted statement for the subject and property, with any specified value and exact qualifiers |
| `identity` | An accepted identity containing the named member IDs |
| `passage` | An exact normalized token phrase in the source text |

Call `coverage.evaluate.evaluate_coverage(snapshot, catalog, domain, record, profile, scope)`.
Build the passage catalog for the intended audience. The evaluator uses the same object,
statement, and identity admission as [knowledge maps](knowledge-maps.md#audience-scope-and-facets).
Choose a stable `CoverageScope.scope_id` for the producer's audience and policy, and supply its
applicability tags. Author expectation text and identifiers for that audience. The report
keeps catalog and profile digests, snapshot ID, scope, and completeness. It exposes only
admitted citations and related statement or identity IDs. Diagnostic details stay with the producer.

Relation criteria match through accepted identities and compare typed literals in the domain's
base unit or time basis. An admitted competing statement can make otherwise sufficient evidence
conflicting when its exclusive value disagrees within overlapping scope and time. An active
unqualified statement can dispute a qualified one. Proposed relation evidence or passages
with only term or alias matches yield `weak`. A proposed identity yields
`unresolved-identity` until an accepted identity joins the requested members.

| Status | Interpretation |
| --- | --- |
| `covered` | Admitted evidence satisfies the specified criterion |
| `missing` | A complete scoped catalog has no evidence satisfying the criterion |
| `weak` | Admitted candidate evidence needs verification |
| `conflicting` | Admitted active exclusive statements disagree |
| `unresolved-identity` | The specified identity lacks accepted confirmation in this scope |
| `unknown-input` | A declared partial scope or catalog diagnostic prevents a missing finding |
| `out-of-scope` | The scope lacks a tag required by the expectation |

Reports keep both the producer's completeness declaration and the effective catalog completeness.
An unreadable or missing input blocks absence findings across the supplied scope. Admitted
support, conflict, and uncertainty remain visible in partial scopes. Use narrower catalogs for
independent completeness declarations. Open citations with the
[evidence resolver](evidence-anchors.md).

## Triage and review

`coverage.review.review_queue(report)` returns actionable findings ordered by descending
producer relevance, then conflict, unresolved identity, weak support, missing, and unknown
input. Ties use descending distinct citation count and then expectation ID. Passage criteria
return up to three nearby citations. `adjudicate(...)` saves a verified, dismissed, or deferred
decision with reviewer, time, and reason. Keep the resulting record alongside the source snapshot
to preserve the exact finding and its evaluation basis.

`compare_coverage(before, after)` requires the same collection, scope ID and tags, and pinned
coverage profile. It returns status transitions with both finding IDs. A finding ID is the `cov`
[content key](product-core.md#content-keys) of the snapshot, the expectation ID, and the version
digests of the evaluated basis and the finding. The reports retain the
evidence for each snapshot, including evidence changes within an unchanged status.

The opt-in schema families are
[coverage profile](../../../schemas/kn-ontology.coverage-profile/1.0.0.schema.json),
[coverage report](../../../schemas/kn-ontology.coverage-report/2.0.0.schema.json), and
[coverage review](../../../schemas/kn-ontology.coverage-review/2.0.0.schema.json).

## Planted run

`make evaluate-coverage-profiles RUN_ID=<run-id>` writes the profile, original and updated
reports, incomplete-input controls, adjudication, and result summary under
`$DATA_DIR/coverage/<run-id>/`. Use a new or empty output directory.
The fixture uses ten labeled expectations. New verification evidence closes one calibration
gap, and the original reviewer decision still cites the original snapshot. A declared partial
scope and an unreadable source both yield unknown input for that gap. The review queue contained
five findings before the new source and four after it, with 100% precision and recall on these
planted labels. See the
[task record](../records/0014-knowledge-coverage-stage-2-evaluate-coverage-profiles.md).
