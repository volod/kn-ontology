# kn-ontology Implementation Plan

This plan tracks remaining work. Available behavior belongs in
[current-state documentation](current.md). Product promises and evaluations belong in the
[specification](../design/spec.md). Closed research belongs in the
[closed-research register](future-research.md). Task fields and ordering follow the
[planning workflow](../guide/planning-workflow.md).

Stage 2 changes keep the [initial release](records/0005-project-identity-publish-initial-release.md)
binding: `make check-compatibility` compares each change to the
[release baseline](current/product-core.md#release-compatibility). Stage 2B builds anchors,
profiles, maps, and coverage checks on the [source snapshots](current/source-snapshots.md).
Stage 2C validates those contracts in the two primary workflows and the structured and media
pilots. book-ocr already pins the library directly. KN Event Horizon and loc-lm-bench inherit
that dependency through book-ocr. Consumer rollouts and package-level acceptance live in their
own repositories. See the [release stages](../design/spec.md#release-stages).

## Agent Implementation Tasks

No agent implementation tasks are open.

## Human-Assisted Tasks

No human-assisted tasks are open.
