"""Build a passage catalog from producer-admitted, revision-pinned text spans."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Literal

from kn_ontology.anchors.resolve import AnchorFailure, ArtifactReader, read_artifact
from kn_ontology.anchors.selectors import decode_text, select_text
from kn_ontology.contracts.anchors import EvidenceReference, reference_id
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.passages import (
    Passage,
    PassageCatalog,
    PassageCode,
    PassageDiagnostic,
    PassageLocation,
    PassagePartition,
    PassageSpec,
    SourcePassages,
    passage_id,
    passage_revision_id,
)
from kn_ontology.contracts.snapshot import (
    Completeness,
    SnapshotArtifact,
    SnapshotSource,
    SourceSnapshot,
)
from kn_ontology.keys import version_digest


def build_passage_catalog(
    snapshot: SourceSnapshot,
    reader: ArtifactReader,
    sources: Iterable[SourcePassages],
    *,
    completeness: Completeness,
    reuse: PassageCatalog | None = None,
) -> PassageCatalog:
    """Build or reuse each exact admitted source partition, with scoped input diagnostics."""
    inputs = sorted(sources, key=lambda row: row.source_id)
    if len({row.source_id for row in inputs}) != len(inputs):
        raise ValueError("duplicate sources in passage scope")
    revisions = {row.source_id: row for row in snapshot.sources}
    cached = _reusable(snapshot, reuse)
    partitions: list[PassagePartition] = []
    diagnostics = [PassageDiagnostic(code="scope-partial")] if completeness == "partial" else []
    for source in inputs:
        revision = revisions.get(source.source_id)
        if problem := _source_problem(source, revision):
            diagnostics.append(PassageDiagnostic(code=problem, source_id=source.source_id))
        if revision is None or revision.revision_id != source.revision_id:
            continue
        partition, problems = _partition(reader, revision, source, cached.get(source.source_id))
        partitions.append(partition)
        diagnostics.extend(problems)
    return PassageCatalog(
        collection=snapshot.collection,
        snapshot_id=snapshot.snapshot_id,
        declared_completeness=completeness,
        partitions=tuple(partitions),
        diagnostics=tuple(diagnostics),
    )


def catalog_bytes(catalog: PassageCatalog) -> bytes:
    """The catalog's canonical, ASCII JSON bytes."""
    return json_bytes(catalog.model_dump(mode="json"))


def _source_problem(
    source: SourcePassages, revision: SnapshotSource | None
) -> Literal["missing-input", "missing-source", "stale-revision", "unrefreshed"] | None:
    if source.revision_id is None:
        return "missing-input"
    if revision is None:
        return "missing-source"
    if revision.revision_id != source.revision_id:
        return "stale-revision"
    return None if revision.refreshed else "unrefreshed"


def _reusable(
    snapshot: SourceSnapshot, catalog: PassageCatalog | None
) -> dict[str, PassagePartition]:
    if catalog is None or catalog.collection != snapshot.collection:
        return {}
    failed = {row.source_id for row in catalog.diagnostics if row.passage_id is not None}
    return {row.source_id: row for row in catalog.partitions if row.source_id not in failed}


def _ordered_specs(specs: tuple[PassageSpec, ...]) -> list[PassageSpec]:
    ordered: list[PassageSpec] = []
    for row in sorted(specs, key=lambda item: item.ordinal):
        aliases = {alias.model_dump_json(): alias for alias in row.aliases}
        ordered.append(
            row.model_copy(update={"aliases": tuple(aliases[key] for key in sorted(aliases))})
        )
    return ordered


def restrict_passage_catalog(
    catalog: PassageCatalog, references: Collection[str]
) -> PassageCatalog:
    """Keep only exact reference IDs and preserve the input scope's completeness."""
    partitions: list[PassagePartition] = []
    location_fields = set(PassageLocation.model_fields)
    for row in catalog.partitions:
        passages = tuple(
            item for item in row.passages if reference_id(item.reference) in references
        )
        if not passages:
            continue
        specs = tuple(
            PassageSpec.model_validate(
                {
                    **item.model_dump(include=location_fields),
                    "artifact": item.reference.artifact,
                    "selector": item.reference.selector,
                }
            )
            for item in passages
        )
        partitions.append(
            row.model_copy(
                update={
                    "passages": passages,
                    "input_sha256": _spec_digest(_ordered_specs(specs)),
                }
            )
        )
    # Passage diagnostics cannot be assigned to a facet. Keep their scoped completeness.
    return catalog.model_copy(
        update={
            "partitions": tuple(partitions),
            "diagnostics": (),
            "declared_completeness": "partial"
            if catalog.diagnostics
            else catalog.declared_completeness,
        }
    )


def _spec_digest(specs: list[PassageSpec]) -> str:
    return version_digest([row.model_dump(mode="json") for row in specs])


def _partition(
    reader: ArtifactReader,
    revision: SnapshotSource,
    source: SourcePassages,
    cached: PassagePartition | None,
) -> tuple[PassagePartition, list[PassageDiagnostic]]:
    specs = _ordered_specs(source.passages)
    digest = _spec_digest(specs)
    if cached and (cached.revision_id, cached.input_sha256) == (revision.revision_id, digest):
        return cached, []
    return _build_partition(reader, revision, specs, digest)


@dataclass(frozen=True, slots=True)
class _TextArtifact:
    manifest: SnapshotArtifact
    text: str


type _ArtifactInput = (
    _TextArtifact | Literal["unknown-artifact", "artifact-integrity", "undecodable"]
)


def _open_artifact(
    reader: ArtifactReader, revision: SnapshotSource, row: SnapshotArtifact | None
) -> _ArtifactInput:
    if row is None:
        return "unknown-artifact"
    try:
        return _TextArtifact(row, decode_text(read_artifact(reader, revision, row), row.path))
    except OSError:
        return "artifact-integrity"
    except AnchorFailure as error:
        return "undecodable" if error.code == "undecodable" else "artifact-integrity"


def _build_partition(
    reader: ArtifactReader, revision: SnapshotSource, specs: list[PassageSpec], digest: str
) -> tuple[PassagePartition, list[PassageDiagnostic]]:
    manifest = {row.path: row for row in revision.artifacts}
    opened: dict[str, _ArtifactInput] = {}
    passages: list[Passage] = []
    diagnostics: list[PassageDiagnostic] = []
    for spec in specs:
        if spec.artifact not in opened:
            opened[spec.artifact] = _open_artifact(reader, revision, manifest.get(spec.artifact))
        row = _build_passage(revision, spec, opened[spec.artifact])
        if isinstance(row, Passage):
            passages.append(row)
        else:
            diagnostics.append(row)
    return (
        PassagePartition(
            source_id=revision.source_id,
            revision_id=revision.revision_id,
            input_sha256=digest,
            passages=tuple(passages),
        ),
        diagnostics,
    )


def _build_passage(
    revision: SnapshotSource, spec: PassageSpec, artifact: _ArtifactInput
) -> Passage | PassageDiagnostic:
    identifier = passage_id(revision.source_id, spec.document_id, spec.key)
    problem: PassageCode
    if isinstance(artifact, _TextArtifact):
        try:
            original = select_text(artifact.text, spec.selector)
        except AnchorFailure:
            problem = "out-of-range"
        else:
            return _passage(revision, spec, artifact.manifest, identifier, original)
    else:
        problem = artifact
    return PassageDiagnostic(
        code=problem, source_id=revision.source_id, passage_id=identifier, language=spec.language
    )


def _passage(
    revision: SnapshotSource,
    spec: PassageSpec,
    row: SnapshotArtifact,
    identifier: str,
    text: str,
) -> Passage:
    return Passage(
        document_id=spec.document_id,
        section_path=spec.section_path,
        key=spec.key,
        ordinal=spec.ordinal,
        language=spec.language,
        aliases=spec.aliases,
        passage_id=identifier,
        passage_revision_id=passage_revision_id(identifier, text),
        reference=EvidenceReference(
            source_id=revision.source_id,
            revision_id=revision.revision_id,
            artifact=row.path,
            artifact_sha256=row.sha256,
            selector=spec.selector,
        ),
        text=text,
    )
