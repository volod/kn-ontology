# 0010 -- stage-2-define-profiles-and-statements

## Work contract

```markdown
#### stage-2-define-profiles-and-statements

- Serves: `domain-profiles` -- [Domain profiles and qualified statements](../design/spec.md#domain-profiles-and-qualified-statements)
- Agent status: CLEAR
- Dependencies: [Evidence references](current/evidence-anchors.md) for statement evidence.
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
```

## Implementation and decisions

- Contracts. `contracts/profiles.py` defines `DomainProfile`, the `kn-ontology.domain-profile`
  `1.0.0` family, and `ProfileRef`. `contracts/statements.py` defines producer objects, typed
  values, qualifiers, the three times, provenance, and `Statement`. `contracts/statement_set.py`
  defines decisions, identity proposals, reviewed rows, conflicts, and `StatementSet`, the
  `kn-ontology.statements` `1.0.0` family. `contracts/profile_diagnostics.py` holds the
  diagnostics the producer keeps. Both families are opt-in `EXTENSION_FAMILIES` entries, and
  `make generate-contracts` committed their schemas. `FAMILIES`, the default exports, and the
  released schema bytes are unchanged.
- Domain behavior lives in `profiles/`. `validate.py` has the one validator for every profile,
  `values.py` handles datatypes, units, and intervals, `review.py` the decision log and replay,
  `identity.py` mapping and review identities and leads, `conflicts.py` conflict findings, and
  `build.py` builds the record.
- Decision: statement IDs digest everything the statement says, including evidence and
  provenance. A competing claim from another source is a separate statement that stays
  traceable, as changed evidence makes a new taxonomy proposal.
- Decision: everything starts `proposed`, and only a recorded decision changes state. Decisions
  apply in `decided_at` order, then by ID, so replay does not depend on read order. Rejected and
  superseded rows stay in the record with their evidence and decision IDs. A supersession names an
  accepted replacement of the same property and subject or accepted identity.
- Decision: reuse taxonomy mappings and the review port rather than add a parallel mechanism.
  Object mappings use `MappingKind` and `MappingState`, profiles pin `ReferenceScheme` rows and
  are checked against loaded `Scheme` concepts, and decisions persist through `ReviewStore` like
  taxonomy verdicts. An accepted `exactMatch` between objects of one type forms an identity
  without a further decision. Any other shared reference is an `unsafe-identity` lead.
- Decision: a shared label is a `shared-label` lead and never a merge. Identities need members of
  one type, and accepted identities are disjoint.
- Decision: conflicts need an `exclusive` property, active states, one subject or identity,
  different values, overlapping scope qualifiers, and overlapping `effective` intervals. Quantities
  compare exactly in the base unit through declared rational factors, and times as UTC instants.
  Event and recording times never scope a conflict.
- Decision: diagnostics stay with the producer, as anchor diagnostics do. A malformed statement
  is targeted by its payload digest (`payload-...`), since a stated ID cannot be trusted.
- Fixtures and run. `testing/profiles.py`, `testing/statements.py`,
  `testing/session_statements.py`, `testing/observation_statements.py`, and `testing/review.py`
  plant the two profiles over the anchor fixtures' transcript and plan records.
  `devtools/profile_statements.py`, run by `make validate-domain-profiles`, checks them.
- Fixes during the work: a literal datetime compared by its offset text, so equal instants in two
  offsets would have conflicted. They now compare as UTC instants
  (`test_times_compare_as_instants`). The diagnostics moved to their own module to keep
  `statement_set.py` under the size target. Three functions were split to meet the cognitive
  complexity gate.

## Acceptance evidence

Status: accepted.

Run `$DATA_DIR/stage-2/20261211-profiles-final/profiles/report.json` reports `passed: true`. Both
profiles report `all_cases_match`, `conflicts_match`, `findings_match`, `evidence_resolves`,
`replay_identical`, and `stored_log_identical`. `session-notes` has 19 named cases, 8 objects,
9 statements, 8 applied decisions, and 15 diagnostics. `field-ops` has 21 named cases, 5
objects, 10 statements, 8 applied decisions, and 11 diagnostics.

- Refuse invalid types, units, and qualifier values. The same validator refuses, with distinct
  codes: wrong subject and object endpoint types, an unknown object type, property, or object,
  `USD` and `kg` units, a string where a quantity belongs, the unmappable status `maybe`, the
  stance `neutral` and status `estimated`, the undeclared qualifiers `mood` and `weather`, a
  missing required qualifier, another profile version, and a payload without evidence.
  Refused inputs never enter the record (`test_refused_inputs_stay_out_of_the_record`).
- Keep homonyms apart. The component and the idea labelled "Thermal probe" stay separate with a
  `shared-label` lead. Their cross-type identity proposal is refused (`identity-type`), and the
  component's `closeMatch` is an `unsafe-identity` lead. The two people named Ana stay apart after
  a reviewer rejects merging them.
- An accepted identity groups references while every member keeps its evidence. Each session's
  "Pulse probe" object has an accepted `exactMatch` to the pinned probe concept, and the two form
  one accepted mapping identity. Both members keep their own object record and evidence. The beta
  choices of `s1` and `s2` pulse probes are one value, so they do not conflict
  (`test_a_value_through_an_accepted_identity_is_the_same_value`). Mapping identities that share
  a member accept only the first.
- Report conflicts in overlapping scopes and preserve disjoint ones. These pairs conflict: the
  accepted thermal-probe choice and the model's pulse-probe suggestion; observed 2.5 h and 150 min
  against a 4 h estimate; and a crew assignment overlapping both the excavator week and the truck
  period. These do not: 2.5 h and 150 min, planned against observed, the storm scenario, project
  beta, the excavator and truck periods that touch at one instant, and statements that differ only
  in event or recording time.
- Review, rejection, supersession, and replay preserve evidence and decision provenance. The
  first probe choice is `superseded` by the final choice with its two decisions. The model status
  suggestion is `rejected`, and a later attempt to accept it is refused (`invalid-decision`). Plan
  revision `r1` is superseded by `r2`. Each reviewed row keeps its full statement, and each
  decision keeps its reviewer, reason, and time. The review store refuses a duplicate, an
  impossible transition, and a supersession before its replacement is accepted. A rebuild from
  the stored log is byte-identical, and a replay from reversed inputs gives identical record and
  diagnostic bytes.
- Every evidence reference of both records resolves through `EvidenceResolver` against the
  published planted store: 5 session references and 6 plan references, with no diagnostics.
- `make ci` passed with 276 tests (234 before). `make quality` passed with 94% branch coverage
  overall, Markdown lint, and the source and wheel build, and the sdist includes both new
  schemas. `make check-compatibility` and `make check-compatibility-clean-env` (Python 3.12.3)
  reported `Matches the release-v1.0.0.json release baseline.`

## Handoff

- Plan: 10 tasks (10 agent, zero human) before; 9 tasks (9 agent, zero human) after.
- `domain-profiles` is now `shipped` and links the [domain profile page](../current/domain-profiles.md).
- `stage-2-project-knowledge-maps` and `stage-2-evaluate-arxiv-int-adapter` now require only
  `stage-2-index-source-passages`. `stage-2-pilot-ss-video-observations` and
  `stage-2-pilot-fl-op-plan-revisions` have no open prerequisite. Their dependencies link the
  validator or identity sections.
- Facets are declared and validated, but no view uses them yet. `stage-2-project-knowledge-maps`
  owns the facet views and the review view of conflicts and proposals.
- The statement record includes proposed and rejected statements for audit. Producers choose
  which review audience receives it and authorize the evidence it cites.
