"""Small Markdown sources with planted glossary claims and body statements."""

from dataclasses import replace

from kn_ontology.contracts.evidence import NoteLocator, PageLocator
from kn_ontology.ontology.claims import Claims, Span, TermClaim
from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document

_SHARED = ("Sensor", "A device that responds to a signal.")
_PRIMARY_TERMS = (
    _SHARED,
    ("Pulse probe", "A sensor that detects pulses."),
    ("Timing module", "A component that keeps time."),
)
_SECONDARY_TERMS = (_SHARED, ("Thermal probe", "A sensor that detects heat."))


_PRIMARY_PASSAGE = (
    "# Pulse probe\n"
    "Pulse probe, also called Pulse detector, records a signal.\n"
    "Pulse probe is a type of Sensor.\n"
    "Timing module is part of Pulse probe.\n"
    "Sensor is a type of Unknown device.\n"
    "Pulse probe may be a Timing module.\n"
    "The Pu1se probe was calibrated.\n"
)
# The one edit that makes the revised primary source: a sentence appended to its body.
_PRIMARY_REVISION = "Pulse probe is a type of Timing module.\n"


def planted_source() -> tuple[MemoryEvidenceSource, Claims]:
    """Glossary, aliases, relations, a speculative claim, and a spelling near-miss."""
    return _example("pulse", _PRIMARY_TERMS, _PRIMARY_PASSAGE)


def planted_revised_source() -> tuple[MemoryEvidenceSource, Claims]:
    """The primary source after one edit: its body gains one relation sentence."""
    return _example("pulse", _PRIMARY_TERMS, _PRIMARY_PASSAGE + _PRIMARY_REVISION)


def planted_second_source() -> tuple[MemoryEvidenceSource, Claims]:
    """A distinct source sharing the Sensor concept with the primary fixture."""
    return _example("thermal", _SECONDARY_TERMS, "Thermal probe is a type of Sensor.\n")


def _example(
    prefix: str, terms: tuple[tuple[str, str], ...], passage: str
) -> tuple[MemoryEvidenceSource, Claims]:
    glossary = markdown_document(
        f"{prefix}-glossary.md",
        "".join(f"{label}: {definition}\n" for label, definition in terms),
        "glossary",
        note=NoteLocator(kind="note", file=f"{prefix}-glossary.md", anchor="terms"),
    )
    body = markdown_document(
        f"{prefix}-body.md",
        passage,
        note=NoteLocator(kind="note", file=f"{prefix}-body.md", anchor="passage"),
        page=PageLocator(kind="page", page=1, block_id="passage"),
    )
    if passage.startswith("# "):
        split = passage.index("\n")
        fragment = body.fragments[0]
        body = replace(
            body,
            fragments=(
                replace(fragment, char_end=split),
                replace(fragment, char_start=split + 1),
            ),
        )
    claims = Claims()
    start = 0
    for label, definition in terms:
        label_end = start + len(label)
        definition_start = label_end + len(": ")
        stop = definition_start + len(definition)
        claims.terms.append(
            TermClaim(
                Span(glossary, start, label_end),
                "glossary",
                "glossary",
                definition=Span(glossary, definition_start, stop),
                entry=Span(glossary, start, stop),
            )
        )
        start = stop + len("\n")
    return MemoryEvidenceSource.from_documents(glossary, body), claims
