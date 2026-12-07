"""Check index locators and look for one-edit variants in their expected context."""

import hashlib
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from kn_ontology.contracts.evidence import EvidenceSpan
from kn_ontology.contracts.ontology import (
    BookOntology,
    IndexLocator,
)
from kn_ontology.contracts.taxonomy import BookTaxonomyMappings
from kn_ontology.contracts.term_candidates import BookTermCandidates
from kn_ontology.lexicon.evidence import (
    FlagReason,
    LexiconFlag,
    Passage,
    RecognitionText,
    singular_phrase,
    words,
)
from kn_ontology.port import ConfusionClass

_MIN_TOKEN = 5
_MIN_CONFUSION_TOKEN = 3
Phrase = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Label:
    text: str
    evidence: EvidenceSpan
    mapping_id: str | None = None


def lexicon_flags(
    text: RecognitionText,
    book: BookOntology,
    candidates: BookTermCandidates,
    alignment: BookTaxonomyMappings | None,
) -> Iterator[LexiconFlag]:
    expected: dict[int, dict[Phrase, Label]] = defaultdict(dict)
    locators: dict[int, list[tuple[IndexLocator, set[Phrase]]]] = defaultdict(list)
    references = _reference_labels(alignment)
    for concept in book.concepts:
        labels = [
            Label(concept.label, concept.evidence[0]),
            *(Label(alias.label, alias.evidence[0]) for alias in concept.aliases),
        ]
        forms = set(_labels(labels))
        labels.extend(references.get(concept.concept_id, []))
        for locator in concept.index_locators:
            page = locator.pdf_page
            if page is None:
                yield _locator_flag(text, locator)
                continue
            locator_label = Label(locator.heading, locator.evidence)
            expected[page].update(_labels([*labels, locator_label]))
            locators[page].append((locator, forms | set(_labels([locator_label]))))
    known = _section_labels(text, candidates, expected)
    known.update(words(concept.label) for concept in book.concepts)
    known.update(words(alias.label) for concept in book.concepts for alias in concept.aliases)
    known.update(words(label.text) for labels in references.values() for label in labels)
    for page, page_labels in sorted(expected.items()):
        yield from _page_flags(text, page, page_labels, locators[page], known)


def _labels(labels: list[Label]) -> dict[Phrase, Label]:
    return {key: label for label in labels if (key := words(label.text))}


def _reference_labels(alignment: BookTaxonomyMappings | None) -> dict[str, list[Label]]:
    found: dict[str, list[Label]] = defaultdict(list)
    if alignment is not None:
        for row in alignment.mappings:
            if row.state == "accepted":
                found[row.concept_id].append(
                    Label(row.reference_label, row.evidence[0], row.mapping_id)
                )
    return found


def _section_labels(
    text: RecognitionText, candidates: BookTermCandidates, expected: dict[int, dict[Phrase, Label]]
) -> set[Phrase]:
    topics: dict[str, list[tuple[Phrase, Label]]] = defaultdict(list)
    known: set[Phrase] = set()
    for row in candidates.candidates:
        key = words(row.label)
        if not key:
            continue
        if row.evidence.method != "printed-measure":
            known.add(key)
        if row.evidence.method == "heading":
            node = text.docs[row.evidence.doc_id].node_id
            topics[node].append((key, Label(row.label, row.evidence)))
    for node, labels in topics.items():
        for page in text.nodes[node]:
            for key, label in labels:
                expected[page].setdefault(key, label)
    return known


def _page_flags(
    text: RecognitionText,
    page: int,
    labels: dict[Phrase, Label],
    locators: list[tuple[IndexLocator, set[Phrase]]],
    known: set[Phrase],
) -> Iterator[LexiconFlag]:
    passages = text.pages[page]
    if not passages:
        return
    found: set[Phrase] = set()
    by_size: dict[int, dict[Phrase, Label]] = defaultdict(dict)
    for key, label in labels.items():
        by_size[len(key)][key] = label
    for passage in passages:
        yield from _scan_passage(text, passage, by_size, known, found)
    missing = [
        locator
        for locator, forms in locators
        if found.isdisjoint(singular_phrase(form) for form in forms)
    ]
    if missing:
        digest = hashlib.sha256(
            "\0".join(passage.span.text for passage in passages).encode("utf-8")
        ).hexdigest()
        for locator in missing:
            yield _locator_flag(text, locator, digest)


def _scan_passage(
    text: RecognitionText,
    passage: Passage,
    by_size: dict[int, dict[Phrase, Label]],
    known: set[Phrase],
    found: set[Phrase],
) -> Iterator[LexiconFlag]:
    for size, choices in by_size.items():
        for start, phrase in passage.phrases(size):
            simplified = singular_phrase(phrase)
            found.add(simplified)
            if phrase not in known and simplified not in known and phrase not in choices:
                yield from _variants(text, passage, start, phrase, choices)


def _variants(
    text: RecognitionText,
    passage: Passage,
    start: int,
    phrase: Phrase,
    choices: dict[Phrase, Label],
) -> Iterator[LexiconFlag]:
    for key, label in choices.items():
        if singular_phrase(phrase) == singular_phrase(key):
            continue
        match = _near_miss(phrase, key, text.confusion)
        if match is None:
            continue
        evidence = passage.cite(start, len(phrase))
        if evidence:
            yield text.flag(
                "near-miss",
                text.text(evidence[0]),
                label.text,
                [*evidence, label.evidence],
                confusion=match or None,
                mapping_id=label.mapping_id,
            )


def _locator_flag(
    text: RecognitionText, locator: IndexLocator, context_digest: str = ""
) -> LexiconFlag:
    reason: FlagReason = "mapping-gap" if locator.pdf_page is None else "index-term-absent"
    return text.flag(
        reason,
        locator.printed,
        locator.heading,
        [locator.evidence],
        target_page=locator.pdf_page,
        context_digest=context_digest,
    )


def _near_miss(phrase: Phrase, key: Phrase, confusion: ConfusionClass | None) -> str | None:
    changed = [
        (actual, label) for actual, label in zip(phrase, key, strict=True) if actual != label
    ]
    if len(changed) != 1:
        return None
    return _single_edit(*changed[0], confusion)


def _single_edit(actual: str, label: str, confusion_class: ConfusionClass | None) -> str | None:
    width = min(len(actual), len(label))
    if width < _MIN_CONFUSION_TOKEN or abs(len(actual) - len(label)) > 1:
        return None
    first = next((i for i, (a, b) in enumerate(zip(actual, label, strict=False)) if a != b), width)
    if len(actual) == len(label):
        if actual[first + 1 :] != label[first + 1 :]:
            return None
        confusion = confusion_class(label, actual, first) if confusion_class else None
        if confusion or width >= _MIN_TOKEN:
            return confusion or ""
        return None
    longer, shorter = sorted((actual, label), key=len, reverse=True)
    return "" if width >= _MIN_TOKEN and longer[first + 1 :] == shorter[first:] else None
