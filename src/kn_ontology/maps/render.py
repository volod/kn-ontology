"""Deterministic, standalone JSON and Markdown map exports."""

import string
from collections.abc import Iterable, Iterator

from kn_ontology.contracts.anchors import TextSelector
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.contracts.knowledge_map import KnowledgeMap, MapEdge, MapEvidence, MapNode
from kn_ontology.contracts.statement_set import ReviewDecision
from kn_ontology.contracts.statements import Statement
from kn_ontology.vault.metadata import ascii_markdown

_TITLES = {
    "topic": "Topics and prerequisites",
    "source": "Sources and evidence",
    "cross-source": "Cross-source alignments",
    "review": "Review and conflicts",
}
_MARKDOWN_TEXT = str.maketrans({char: f"&#{ord(char)};" for char in string.punctuation})


def map_json(view: KnowledgeMap) -> bytes:
    return json_bytes(view.model_dump(mode="json"))


def map_markdown(view: KnowledgeMap) -> bytes:
    """Render stable fragment links and escape producer text as literal Markdown content."""
    nodes = {row.node_id: row for row in view.nodes}
    claims = {
        edge.claim.reviewed.statement.statement_id: edge.edge_id
        for edge in view.edges
        if edge.claim is not None
    }
    lines = [
        f"# {_TITLES[view.kind]}",
        "",
        f"Snapshot `{view.snapshot_id}` ({view.completeness})",
        "",
        "## Nodes",
        "",
    ]
    for row in view.nodes:
        lines.extend(_node(row))
    lines.extend(("", "## Edges", ""))
    for row_edge in view.edges:
        lines.extend(_edge(row_edge, nodes, claims))
    if view.conflicts:
        lines.extend(_conflicts(view, claims))
    if view.facets:
        lines.extend(("", "## Facets", ""))
        lines.extend(
            f"- {_text(row.facet)}, {_text(row.value)} ({row.count})" for row in view.facets
        )
    lines.extend(("", "## Evidence", ""))
    lines.extend(_evidence(row_evidence) for row_evidence in view.evidence)
    return ascii_markdown("\n".join(lines).rstrip() + "\n").encode("ascii")


def _conflicts(view: KnowledgeMap, claims: dict[str, str]) -> Iterator[str]:
    yield from ("", "## Conflicts", "")
    for found in view.conflicts:
        pair = " and ".join(
            f"[statement {index}](#{claims[key]})"
            for index, key in enumerate(found.statements, start=1)
        )
        yield f"- Conflicting {_text(found.property)} claims: {pair}"


def _node(row: MapNode) -> Iterator[str]:
    yield f'- <a id="{row.node_id}"></a>{_text(row.label)} ({row.kind}){_citations(row.evidence)}'
    if row.text is not None:
        yield f"  - {_text(row.text)}"
    if row.alignment is not None:
        alignment = row.alignment.reviewed
        yield f"  - {alignment.state} ({alignment.identity.basis})"
        reference = alignment.identity.reference
        if reference is not None:
            yield f"  - {_text(reference.scheme_id)} / {_text(reference.reference_id)}"
        yield from _decisions(row.alignment.decisions)


def _edge(row: MapEdge, nodes: dict[str, MapNode], claims: dict[str, str]) -> Iterator[str]:
    subject = f"[{_text(nodes[row.subject].label)}](#{row.subject})"
    target = f"[{_text(nodes[row.object].label)}](#{row.object})"
    yield (
        f'- <a id="{row.edge_id}"></a>{subject} -> {target} '
        f"({_text(row.relation)}){_citations(row.evidence)}"
    )
    if row.claim is not None:
        reviewed = row.claim.reviewed
        prov = reviewed.statement.provenance
        actor = f" / {_text(prov.agent)}" if prov.agent is not None else ""
        yield f"  - {reviewed.state} ({_text(prov.producer)} / {_text(prov.method)}{actor})"
        yield from (
            f"  - {_text(item.name)} = {_text(item.value)}"
            for item in reviewed.statement.qualifiers
        )
        yield from _times(reviewed.statement)
        yield from _decisions(row.claim.decisions)
        if reviewed.superseded_by is not None:
            yield f"  - [Replacement statement](#{claims[reviewed.superseded_by]})"


def _times(statement: Statement) -> Iterator[str]:
    for label, interval in (
        ("Event time", statement.event_time),
        ("Effective time", statement.effective),
    ):
        if interval is not None:
            start = _text(interval.start) if interval.start is not None else "unbounded"
            end = _text(interval.end) if interval.end is not None else "unbounded"
            yield f"  - {label} [{start}, {end})"
    if statement.recorded_at is not None:
        yield f"  - Recorded at {_text(statement.recorded_at)}"


def _evidence(row: MapEvidence) -> str:
    ref = row.reference
    citation = f" / {_text(row.citation)}" if row.citation is not None else ""
    selector = ref.selector
    span = (
        f" [{selector.char_start}, {selector.char_end})"
        if isinstance(selector, TextSelector)
        else ""
    )
    return (
        f'- <a id="{row.reference_id}"></a>{_text(ref.source_id)} / '
        f"`{ref.revision_id}` / {_text(ref.artifact)}{span}{citation}"
    )


def _decisions(rows: Iterable[ReviewDecision]) -> Iterator[str]:
    for row in rows:
        yield (
            f"  - {row.verdict} by {_text(row.reviewer)} on "
            f"{_text(row.decided_at)}: {_text(row.reason)}"
        )


def _citations(keys: tuple[str, ...]) -> str:
    return "".join(f" [evidence {index}](#{key})" for index, key in enumerate(keys, start=1))


def _text(value: str) -> str:
    return " ".join(value.split()).translate(_MARKDOWN_TEXT)
