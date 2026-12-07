from kn_ontology.candidates.config import CandidateConfig
from kn_ontology.candidates.extract import collect_candidates
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.ontology.claims import AliasClaim, Claims, Locator, RelationClaim, Span, TermClaim
from kn_ontology.ontology.documents import SourceDoc
from kn_ontology.testing import MemoryEvidenceSource, markdown_document


def _span(doc: SourceDoc, text: str, start: int = 0) -> Span:
    offset = doc.text.index(text, start)
    return Span(doc, offset, offset + len(text))


def test_an_alias_attached_to_a_duplicate_claim_keeps_its_sense() -> None:
    glossary = markdown_document(
        "glossary", "Cell: A battery unit.\nCell: A biological unit.\nBattery cell", "glossary"
    )
    electrical = TermClaim(
        _span(glossary, "Cell"), "glossary", "glossary", _span(glossary, "A battery unit.")
    )
    biological = TermClaim(
        _span(glossary, "Cell", electrical.label.end),
        "glossary",
        "glossary",
        _span(glossary, "A biological unit."),
    )
    duplicate = TermClaim(electrical.label, "glossary", "glossary", electrical.definition)
    index = markdown_document("index", "Cell, 12\nBattery cell, 13", "index")
    indexed = TermClaim(_span(index, "Cell"), "index", "index")
    locator = Locator("13", 3, _span(index, "13"), "Battery cell", fitted=True)
    via_alias = TermClaim(_span(index, "Battery cell"), "index", "index", locators=[locator])
    claims = Claims(
        [electrical, biological, duplicate, indexed, via_alias],
        [
            AliasClaim(
                _span(glossary, "Battery cell"),
                duplicate.label,
                "glossary-parenthetical",
                duplicate,
            )
        ],
    )

    record = assemble_ontology(MemoryEvidenceSource.from_documents(glossary, index), claims)

    battery, biology = record.concepts
    assert (battery.key, battery.definition) == ("cell#1", "A battery unit.")
    assert biology.key == "cell#2" and not biology.aliases
    assert [alias.label for alias in battery.aliases] == ["Battery cell"]
    assert [item.pdf_page for item in battery.index_locators] == [3]
    (ambiguous,) = record.proposals
    assert (ambiguous.label, ambiguous.reason) == ("Cell", "ambiguous-term")
    assert set(ambiguous.candidates) == {battery.concept_id, biology.concept_id}


def test_conflicting_body_alias_revokes_glossary_alias_and_preserves_review_evidence() -> None:
    glossary = markdown_document(
        "glossary", "Pulse probe\nSensor\nPulse detector\nMissing device\nLost alias", "glossary"
    )
    body = markdown_document(
        "body",
        "Sensor, also called a Pulse detector, is active.\n"
        "Another device, also called a Timer, is active.\n"
        "Pulse probe consists of Sensors and the Monitor.\n"
        "Pulse probe is a type of Pulse probe.\n"
        "Unlisted widget is part of Other widget.\n",
    )
    probe, sensor = (_span(glossary, label) for label in ("Pulse probe", "Sensor"))
    claims = Claims(
        [TermClaim(term, "glossary", "glossary") for term in (probe, sensor)],
        [
            AliasClaim(_span(glossary, "Pulse detector"), probe, "glossary-also-called"),
            AliasClaim(
                _span(glossary, "Lost alias"), _span(glossary, "Missing device"), "glossary-see"
            ),
        ],
    )
    source = MemoryEvidenceSource.from_documents(glossary, body)
    record = assemble_ontology(source, claims)
    first, second = record.concepts
    assert not first.aliases and not second.aliases
    (relation,) = record.relationships
    assert (relation.subject, relation.kind, relation.object) == (
        second.concept_id,
        "part-of",
        first.concept_id,
    )
    assert {(row.kind, row.label, row.reason) for row in record.proposals} == {
        ("alias", "Pulse detector", "ambiguous-alias"),
        ("alias", "Lost alias", "ungrounded-endpoint"),
        ("relationship", "Pulse probe consists of Sensors and the Monitor.", "ungrounded-endpoint"),
    }
    conflicts = [row for row in record.proposals if row.label == "Pulse detector"]
    assert {row.method for row in conflicts} == {"glossary-also-called", "pattern-also-called"}
    for row in conflicts:
        assert set(row.candidates) == {first.concept_id, second.concept_id}
        docs = {doc.doc_id: doc.text for doc in source.docs}
        assert any(
            docs[span.doc_id][span.char_start : span.char_end] == row.label for span in row.evidence
        )


def test_unresolved_apparatus_and_statements_preserve_only_resolved_candidates() -> None:
    text = "Sensor: A [[unknown]] device.\n[[unreadable]]"
    glossary = markdown_document(
        "glossary",
        text,
        "glossary",
        markers=tuple(
            (text.index(token), text.index(token) + len(token))
            for token in ("[[unknown]]", "[[unreadable]]")
        ),
    )
    index = markdown_document("index", "Sensor\nProbe\n[?]", "index", markers=((13, 16),))
    body = markdown_document("body", "Probe is a type of S[?]or.", markers=((20, 23),))
    sensor, probe, unreadable = (_span(index, label) for label in ("Sensor", "Probe", "[?]"))
    statement = _span(index, "Sensor\nProbe")
    cross_ref = RelationClaim("related", sensor, probe, statement, "index-see-also")
    claims = Claims(
        [
            TermClaim(
                _span(glossary, "Sensor"),
                "glossary",
                "glossary",
                _span(glossary, "A [[unknown]] device."),
            ),
            TermClaim(_span(glossary, "[[unreadable]]"), "glossary", "glossary"),
            TermClaim(probe, "index", "index"),
            TermClaim(unreadable, "index", "index"),
        ],
        [AliasClaim(unreadable, sensor, "index-see")],
        [
            cross_ref,
            cross_ref,
            RelationClaim("index-subentry", sensor, probe, statement, "index-subentry"),
        ],
    )
    source = MemoryEvidenceSource.from_documents(glossary, index, body)
    record = assemble_ontology(source, claims)
    assert {row.kind for row in record.relationships} == {"related", "index-subentry"}
    assert all(len(row.evidence) == 1 for row in record.relationships)
    assert {(row.kind, row.reason) for row in record.proposals} == {
        (kind, "unresolved-text") for kind in ("concept", "definition", "alias", "relationship")
    }
    candidates = collect_candidates(
        source,
        CandidateConfig(enabled_types=["concept"], gazetteer={"sensor": "concept"}),
        claims,
    )
    rows = {(row.label, row.evidence.role, row.evidence.method) for row in candidates.candidates}
    assert ("Sensor", "term", "gazetteer") in rows
    assert ("Probe", "cross-reference", "index-see-also") in rows
    assert ("Sensor", "index-entry", "index-subentry") in rows
    assert all(
        row.label in {"Sensor", "Probe"} and not row.support for row in candidates.candidates
    )
