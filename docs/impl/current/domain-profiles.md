# Domain Profiles and Qualified Statements

A producer declares what its data means in a versioned **domain profile**. It then validates
typed, qualified statements against that profile and reviews statement and identity proposals.
Conflicting, rejected, and superseded statements stay in the record with their evidence. The
[specification](../../design/spec.md#domain-profiles-and-qualified-statements) states the product
promise. Statement evidence uses [evidence references](evidence-anchors.md#references-and-selectors).

## Profiles

`contracts.profiles.DomainProfile` is the `kn-ontology.domain-profile` record family, version
`1.0.0`, with its [committed schema](../../../schemas/kn-ontology.domain-profile/1.0.0.schema.json).
A profile has a `namespace`, its own semantic `version`, and a `label`. It declares:

| Field | Declares |
| --- | --- |
| `schemes` | Pinned `ReferenceScheme` rows, the same metadata taxonomy mappings carry |
| `object_types` | Type names, optional `broader` types, and an optional pinned SKOS `concept` |
| `properties` | `subject_types`, a `range`, allowed and required `qualifiers`, `exclusive`, and an optional `concept` |
| `qualifiers` | Qualifier fields, each with optional `allowed` values. `scope: true` makes a field a scope |
| `facets` | Property and qualifier names a [map view](knowledge-maps.md#audience-scope-and-facets) may filter by |

A range is `object` with the allowed object `types`, or `literal` with a `datatype`. The
datatypes are `string`, `integer`, `decimal`, `boolean`, `date`, `datetime`, and `quantity`. A
string range may have a closed set of `allowed` values. A quantity range lists its `units`. The
first unit is the base unit, and every other unit gives its exact factor to the base unit as
`numerator`/`denominator`. An endpoint of a broader type also accepts its narrower types.
Validation refuses an undeclared type, qualifier, scheme, or facet, a cycle of broader types, a
required qualifier that is not allowed, and units or allowed values on the wrong datatype.

`profile_ref(profile)` gives the `ProfileRef` that every statement carries: the namespace, the
version, and the SHA-256 of the profile's canonical JSON. A changed profile, including a changed
pinned scheme, no longer matches older statements.

## Objects and statements

`contracts.statements` holds the inputs. A `ProducerObject` has a namespaced `object_id` (the
snapshot logical ID pattern, for example `ramble:person/ana`), a profile `type`, a display
`label`, optional `evidence` references to its mentions, and optional `mappings` to pinned
reference concepts. Each mapping has a `MappingKind` and a `MappingState`. A label never decides
identity, so a concept, a mention, and a producer object stay distinct.

A `Statement` links a `subject` object through a `property` to a `value`. The value is an
`ObjectValue` (`object_id`) or a `LiteralValue` (`value` and optional `unit`). The statement also
carries sorted `qualifiers`, sorted and distinct `evidence` references (at least one), and a
`Provenance` (`producer`, `method`, optional `agent`). Three times keep separate meanings:

- `effective` is the half-open `TimeInterval` in which the statement holds. Only this time
  takes part in conflicts.
- `event_time` is when the source event happened.
- `recorded_at` is when the producer recorded the statement.

A time is an ISO 8601 date (midnight UTC) or a datetime with an explicit offset. An interval
bound may be missing (unbounded). `statement_id` is the `st`
[content key](product-core.md#content-keys) of everything else the statement says: its profile,
subject, property, typed value, qualifier set, times as dates or instants, evidence reference
keys, and provenance. A float literal enters as the exact decimal of its shortest round-trip
text. Other evidence or provenance therefore makes another statement, and a competing claim stays
traceable. `make_statement(body)` adds the ID.

## Validating

`profiles.validate.ProfileValidator(profile, schemes=())` serves every profile.
`objects(inputs)` and `statements(inputs, objects)` accept typed records or their JSON objects
and return the admitted rows by ID and a `ProfileDiagnostic` for each refused input. When
`schemes` are supplied, they must equal the pinned schemes. Every concept that the profile or an
object mapping names must then exist in them. Identical repeats collapse. Two differing objects
with one ID are both refused as `conflicting-object`. Each refused input reports the first
problem found:

| Code | Refuses |
| --- | --- |
| `malformed` | A payload that is not a valid record. Its target is the producer-native `payload-` identifier: the version digest of the payload |
| `profile-mismatch` | A statement that names another profile version or digest |
| `unknown-object-type`, `unknown-scheme`, `unknown-concept` | An object of an undeclared type, or a mapping outside the pinned schemes |
| `unknown-property`, `unknown-object` | An undeclared property, or a subject or object value that was not admitted |
| `subject-type`, `object-type` | An endpoint whose type the property does not accept |
| `datatype` | A literal of the wrong JSON type or format, or a literal where an object is expected (and the reverse) |
| `value-not-allowed`, `unit` | A string outside the allowed set, or a missing, undeclared, or misplaced unit |
| `undeclared-qualifier`, `qualifier-value`, `missing-qualifier` | Qualifier fields the property does not allow, values outside the allowed set, or a missing required field |

Literals must match their datatype exactly. An integer is never a boolean, a decimal must be
finite, a `date` has no time, and a `datetime` needs an offset.

## Review

Every statement and identity proposal starts `proposed`. Only a `ReviewDecision` changes its
state. A decision records the `target`, the `verdict`, the `reviewer`, the `reason`,
`decided_at`, `superseded_by` for a supersession, and `previous`: the decision recorded just
before it, or none for the first. `make_decision(...)` derives its `dec` key, which includes
`previous`. `profiles.review.DecisionLog` records verdicts in order and links each to the head.
The transitions are:

- `proposed` to `accepted` or `rejected`;
- an accepted statement to `superseded`, naming another accepted statement of the same property
  and the same subject or accepted identity.

Rejected and superseded rows are final and keep their statement, evidence, and decision IDs. An
identity cannot be superseded. `profiles.review.apply_decisions` orders a complete log causally
with `decision_order`, then replays it with `replay`. Neither `decided_at` nor a key value orders
it, so two decisions with one timestamp apply in recorded order and the same log gives the same
states in any input order. A log that forks, names an unrecorded predecessor, or has several roots
raises `ReviewOrderError`, an explicit conflict. A decision that does not apply is refused with a
reason. `build_statement_set` orders the complete log before it sets aside decisions about inputs
that were not admitted.

Decisions persist through the producer's `ReviewStore` port, as taxonomy verdicts do.
`save_statement_decision(store, decision)` records a decision only if it follows the recorded
head and the whole log still replays with it. It refuses a duplicate, a decision written against
an older head, and an impossible transition, so a stale writer retries from the new head instead
of forking the log. The caller holds the store lock. `read_statement_decisions(store)` reads
the log back from `statement-decisions.json`.
`testing.review.FolderReviewStore` is a folder-backed example.

## Identity

Equal labels never group objects. Objects of one type whose accepted `exactMatch` mappings name
the same pinned reference concept form a **mapping identity**. It is accepted because its
mappings were, and it needs no further decision. A producer can propose a **review identity**
with `make_identity(label, members)`. It stays proposed until a decision accepts it. Members must
be admitted objects of one type (`identity-type` otherwise). Accepted identities are disjoint:

- A mapping identity that shares a member with an earlier one stays proposed with an
  `overlapping-identity` lead.
- A decision that would accept an overlapping review identity is refused.

An accepted identity groups its members for conflicts and supersession. Every member keeps its
own object record and evidence.

Leads are reviewable diagnostics beside the record, not refusals:

- `shared-label` names objects with one label (case-insensitive) that no accepted identity
  covers. A homonym stays apart until a reviewer decides.
- `unsafe-identity` names objects that share a reference concept without one accepted
  `exactMatch` type, for example through a `closeMatch` or a proposed mapping.
- `unknown-target` names a decision about an input that was not admitted.

## Conflicts

Two statements conflict only when all of the following hold:

- the property is `exclusive`, and both statements are active (`proposed` or `accepted`);
- their subjects are one object or one accepted identity;
- their values differ;
- their scopes overlap: no scope qualifier has two different values, and a missing scope
  qualifier holds in every scope;
- their `effective` intervals overlap.

Values compare exactly. An object compares through its accepted identity, a quantity in the base
unit (`150 min` equals `2.5 h`), a number as a fraction of its written decimal, and a time as a
UTC instant. Event and recording times never matter. Each `ConflictFinding` pairs two statements
and names the property and the subject or identity. Rejecting or superseding a statement removes
its conflicts, and its evidence remains.

## Statement record

`profiles.build.build_statement_set(profile, objects, statements, identities=..., decisions=...,
schemes=...)` validates, reviews, groups, and compares one profile's inputs. It returns a
`StatementReport` with the shareable record and the sorted diagnostics.
`contracts.statement_set.StatementSet` is the `kn-ontology.statements` record family, version
`2.0.0`, with its [committed schema](../../../schemas/kn-ontology.statements/2.0.0.schema.json).
It holds:

- the `ProfileRef`;
- every admitted object, sorted by ID;
- every admitted statement as a `ReviewedStatement` with its `state`, its decision IDs, and
  `superseded_by`;
- the `ReviewedIdentity` rows;
- the applied decisions in order;
- the conflicts.

Validation checks every ID, the sort order, and that statements, identities, decisions, and
conflicts name only rows in the set. Diagnostics stay with the producer
(`contracts.profile_diagnostics`). Each one has a `target_id`, a `refused` or `lead` status, a
code, and a detail line. Input order and repeats change neither output. `statement_set_bytes` and
`diagnostics_bytes` give canonical bytes. `accepted_statements(record)` is the accepted view.

Both families are opt-in `EXTENSION_FAMILIES` entries after the evidence anchor record. The
record includes rejected and proposed statements for audit, so the producer decides which
review audience receives it. The producer also resolves and authorizes each evidence reference
it cites. Consumers keep their domain vocabularies, physical schema, and action policies.

## Planted profiles and run

`kn_ontology.testing.profiles` supplies two profiles that share the validator:

- `transcript_profile(scheme)` (`session-notes`) has people, components (reusing the pinned
  synthetic `sensor` concept), ideas, and decisions. It has `project` and `session` scopes and a
  `stance` qualifier.
- `observation_profile()` (`field-ops`) has tasks, resources, and a narrower `machine` type. Its
  hours are in `h` or `min`, and it has `scenario` and `status` (`planned`/`observed`) scopes.

`testing.session_statements.session_inputs` and `testing.observation_statements.observation_inputs`
build named inputs over the planted transcript and plan records (`testing.anchors`). Each input
has the review state or diagnostic code it must produce, and the fixtures list the planted
conflicts and leads.

`make validate-domain-profiles RUN_ID=<run-id>` publishes the planted session, scene, and plan
sources under `$DATA_DIR/profiles/<run-id>/store`. For each profile it writes
`profile.json`, `statements.json`, `diagnostics.json`, and the `review/` log to
`<namespace>/`. `report.json` covers each profile:

- each named input's expected and observed outcome;
- whether the conflicts and findings match;
- whether every cited reference resolves through `EvidenceResolver`;
- whether a reversed-input replay gives identical bytes;
- whether a rebuild from the decisions saved through the review store gives the identical
  record.

The run fails on an output folder that is not empty.

## Verification

`tests/profiles/test_validate.py` checks every planted expectation for both profiles with one
validator, JSON inputs, repeated and conflicting objects, and scheme pinning.
`tests/profiles/test_review.py` covers retained evidence and decision provenance, store refusals,
decision order, mismatched supersession, orphan decisions, and overlapping identities.
`tests/profiles/test_identity_conflicts.py` covers identity grouping with member evidence,
homonyms, units, scopes, effective time, event and recording time, and half-open intervals.
`tests/profiles/test_values.py` covers each datatype and exact comparison.
`tests/contracts/test_profiles.py` validates the run's records against the exported schemas and
refuses inconsistent profiles, statements, decisions, identities, and conflicts.
`tests/devtools/test_profile_statements.py` runs the planted run.
[Profile and statement record](../records/0010-domain-profiles-stage-2-define-profiles-and-statements.md).
