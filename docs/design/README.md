# Design

The [product specification](spec.md) is the living source of truth for product behavior. It includes
the capability registry, the evaluation contract for each capability, explicit boundaries, and the
process for adding capabilities discovered during implementation.

The registry order is the implementation line followed by the
[forward plan](../impl/plan.md). `make lint-spec-plan` makes disagreement between those documents a
build failure.

The [identifier specification](identifiers.md) fixes the key scheme that the specification's
keys section promises, for kn-ontology and every producer that registers kinds with it.

Current behavior is indexed by [current implementation](../impl/current.md).
