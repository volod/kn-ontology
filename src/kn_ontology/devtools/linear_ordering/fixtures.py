"""Plant orderable, contradictory, and ambiguous synthetic passages."""

from collections.abc import Iterator

from kn_ontology.contracts.evidence import NoteLocator
from kn_ontology.ontology.claims import AliasClaim, Claims, RelationClaim, Span, TermClaim
from kn_ontology.ontology.documents import SourceDoc
from kn_ontology.testing.markdown import MemoryEvidenceSource, markdown_document

type Fixture = tuple[MemoryEvidenceSource, Claims]


def fixtures() -> Iterator[tuple[str, Fixture]]:
    yield "reorderable", _reorderable()
    yield "conflicts", _conflicts()
    yield "ambiguous", _ambiguous()


def _body(name: str, text: str, *, markers: tuple[tuple[int, int], ...] = ()) -> SourceDoc:
    file = f"{name}.md"
    return markdown_document(
        file, text, note=NoteLocator(kind="note", file=file, anchor=name), markers=markers
    )


def _artifact(glossary_text: str, *units: SourceDoc) -> Fixture:
    glossary = markdown_document("glossary.md", glossary_text, "glossary")
    claims = Claims()
    start = 0
    for line in glossary.text.splitlines(keepends=True):
        stop = start + len(line.rstrip("\n"))
        colon = start + line.index(": ")
        claims.terms.append(
            TermClaim(
                Span(glossary, start, colon),
                "glossary",
                "glossary",
                definition=Span(glossary, colon + len(": "), stop),
            )
        )
        start += len(line)
    return MemoryEvidenceSource.from_documents(glossary, *units), claims


def _reorderable() -> Fixture:
    return _artifact(
        "Pulse probe: Detects pulses.\nSensor: Responds to a signal.\n"
        "Timing module: Keeps time.\nDetector: Reports a signal.\n",
        _body("timing", "Timing module is part of Pulse probe.\n"),
        _body(
            "probe",
            "Pulse  detector is ready. Pulse probe, also called Pulse detector, records a signal.\n"
            "Pulse probe is a type of Sensor.\n",
        ),
        _body("background", "A short introduction.\n"),
        _body("sensor", "Sensor starts the lesson.\n"),
    )


def _conflicts() -> Fixture:
    return _artifact(
        "Alpha: A named concept.\nBeta: A second named concept.\n"
        "Rotor: A rotating element.\nEngine: A machine.\n"
        "Gauge: Measures pressure.\nInstrument: Makes a measurement.\n",
        _body("alpha", "Alpha is part of Beta.\n"),
        _body("beta", "Beta is a type of Alpha.\n"),
        _body("rotor", "Rotor is part of Engine.\n"),
        _body("gauge", "Gauge is a type of Instrument.\n"),
        _body("instrument", "Instrument starts the chapter.\n"),
    )


def _ambiguous() -> Fixture:
    source, claims = _artifact(
        "Seal: An animal also called Pinniped.\nSeal: A closure.\n"
        "Sensor: A kind of Instrument.\nInstrument: Makes a measurement.\n"
        "Current pulse: A burst of current.\nPulse probe: Detects pulses.\n",
        _body(
            "observations",
            "Sensor could be misread. Seal occurs here. Pinniped follows. Sensor is visible.\n"
            "Current pulse probe appears. Pulse probe was calibrated.\n",
            markers=((0, len("Sensor")),),
        ),
    )
    animal, _, sensor, *_ = claims.terms
    glossary = animal.label.doc
    alias = glossary.text.index("Pinniped")
    claims.aliases.append(
        AliasClaim(
            Span(glossary, alias, alias + len("Pinniped")),
            animal.label,
            "glossary-also-called",
            claim=animal,
        )
    )
    statement_start = glossary.text.index("A kind of Instrument.")
    obj = statement_start + len("A kind of ")
    claims.relations.append(
        RelationClaim(
            "broader",
            sensor.label,
            Span(glossary, obj, obj + len("Instrument")),
            Span(glossary, statement_start, obj + len("Instrument.")),
            "glossary-kind-of",
            claim=sensor,
        )
    )
    return source, claims
