# Synthetic Reading Order Evaluation

Run `make evaluate-linear-knowledge-ordering` to emit a JSON report to standard output. The
repository evaluator in `kn_ontology.devtools.linear_ordering` assembles three synthetic
artifacts through the library's existing evidence and ontology interfaces.

## Ordering and evidence

Each body document is a reading unit that can move as a whole. Accepted asserted `broader` and
`part-of` relations put the broader concept or whole before the narrower concept or part. Both
orders score these constraints using the first eligible occurrence of each concept, including
offsets within the same unit. A relation with a missing eligible endpoint is reported separately.

The proposed order takes the first source unit whose newly introduced concepts meet their
prerequisites. If every remaining unit is blocked, it keeps those units in source order and
reports the blockers, cycle relationships, and resulting constraint statuses.

For the planted passages, matching uses case-insensitive whole labels and accepted aliases.
Longer phrases take precedence over contained names. Crossing phrases, contested names, and
unresolved source spans are excluded from first-mention links. Links are selected anew for
each order and retain the original document IDs, character ranges, and evidence locators.
The report records proposed links as references to the source spans.

## Results

| Fixture | Constraints satisfied in source order | Constraints satisfied in proposed order |
| --- | --- | --- |
| Reorderable | 0 of 2 | 2 of 2 |
| Conflicts | 1 of 4 | 2 of 4 |
| Ambiguous | 0 of 1 | 0 of 1 |

The conflict fixture gains one independent constraint and reports a cycle and an incompatible
within-unit order. The ambiguous fixture has a missing endpoint and links later eligible
readings where available. The results cover the planted fixtures. The
[task record](../records/0004-linear-knowledge-ordering-evaluate-linear-knowledge-ordering.md)
contains the verification commands, link examples, and run artifacts.
