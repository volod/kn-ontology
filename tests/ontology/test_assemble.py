from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.testing import planted_source


def test_planted_concepts_aliases_relationships_and_evidence() -> None:
    source, claims = planted_source()
    record = assemble_ontology(source, claims)
    labels = {row.concept_id: row.label for row in record.concepts}
    assert set(labels.values()) == {"Pulse probe", "Sensor", "Timing module"}
    probe = next(row for row in record.concepts if row.label == "Pulse probe")
    assert [row.label for row in probe.aliases] == ["Pulse detector"]
    assert {
        (labels[row.subject], row.kind, labels[row.object]) for row in record.relationships
    } == {
        ("Pulse probe", "broader", "Sensor"),
        ("Timing module", "part-of", "Pulse probe"),
    }
    assert [(row.reason, row.object_label) for row in record.proposals] == [
        ("ungrounded-endpoint", "Unknown device"),
    ]
    docs = {doc.doc_id: doc.text for doc in source.docs}
    for row in record.concepts:
        span = row.evidence[0]
        assert docs[span.doc_id][span.char_start : span.char_end] == row.label
    assert record == assemble_ontology(*planted_source())
