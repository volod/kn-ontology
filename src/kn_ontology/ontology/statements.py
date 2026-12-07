"""Explicit relationship statements in running text.

Only a plain declarative sentence counts: ``X is a Y``, ``X is a type of Y``, ``X is part of Y``,
``X consists of A, B, and C``, and ``X, also called Y,``. A negated, hedged, or modal sentence
(``is not a``, ``may be a``, ``is usually a``) matches none of them, so it asserts nothing. The
object of ``is a`` is the longest book term the phrase opens with, followed by the end of the
sentence or a restrictive clause; anything else is printed as the proposal's object.
"""

import re
from collections.abc import Callable, Iterator

from kn_ontology.contracts.ontology import RelationKind
from kn_ontology.ontology.claims import (
    AliasClaim,
    Claims,
    RelationClaim,
    Span,
    list_items,
    trimmed,
)
from kn_ontology.ontology.documents import SourceDoc

# The length of the longest book term ``text`` opens with, or 0.
Prefix = Callable[[str], int]
# Whether ``text`` names a book term.
Known = Callable[[str], bool]

_A = r"(?:(?:a|an|the)\s+)?"
_SUBJECT = r"(?P<s>[^\W\d_][^,;:()]*?)"
_BE = r"\s+(?:is|are)\s+"
_KIND = re.compile(rf"(?i)^{_A}{_SUBJECT}{_BE}(?:an?\s+)?(?:type|kind|form|class|sort)s?\s+of\s+")
_PART = re.compile(rf"(?i)^{_A}{_SUBJECT}{_BE}(?:an?\s+)?part\s+of\s+")
_IS_A = re.compile(rf"(?i)^{_A}{_SUBJECT}{_BE}an?\s+")
_CONSISTS = re.compile(
    rf"(?i)^{_A}{_SUBJECT}\s+(?:consists?\s+of|comprises?|(?:is|are)\s+(?:composed|made\s+up)\s+of)\s+"
)
_PATTERNS: tuple[tuple[re.Pattern[str], RelationKind, str], ...] = (
    (_KIND, "broader", "pattern-kind-of"),
    (_PART, "part-of", "pattern-part-of"),
    (_IS_A, "broader", "pattern-is-a"),
)
_ALSO = re.compile(
    r"(?i)(?:,\s*|\(\s*)also\s+(?:called|known\s+as)\s+(?P<a>[^,;:().]+?)\s*(?=[,;:).]|$)"
)
_BOUNDARY = re.compile(
    r"(?i)^(?:$|[,;:(]|\s+(?:that|which|whose|with|where|used|in|on|at|for|around|between)\b)"
)
# Where an unknown object phrase ends, so a proposal names the noun the sentence used.
_CLAUSE = re.compile(
    r"(?i)[,;:(]|\s(?:that|which|whose|with|where|between|in|on|at|for|around|of)\b"
)
_ARTICLE = re.compile(r"(?i)^(?:a|an|the)\s+")
_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")
_SKIP = ("#", "|", "$", "!", "<", "^", "[", ">")
_SUFFIX_WORDS = 8


def statement_claims(doc: SourceDoc, prefix: Prefix, known: Known) -> Claims:
    """Every explicit relationship and alias statement of one body document."""
    claims = Claims()
    for sentence in _sentences(doc):
        _relation(sentence, prefix, claims)
        _aliases(sentence, known, claims)
    return claims


def _sentences(doc: SourceDoc) -> Iterator[Span]:
    for match in _SENTENCE.finditer(doc.text):
        span = trimmed(doc, match.start(), match.end())
        if span.end > span.start and not span.text.startswith(_SKIP):
            yield span


def _relation(sentence: Span, prefix: Prefix, claims: Claims) -> None:
    body = sentence.masked.rstrip(".!?")
    for pattern, kind, method in _PATTERNS:
        match = pattern.match(body)
        if match is not None:
            subject = _at(sentence, match.start("s"), match.end("s"))
            obj = _object(sentence, match.end(), len(body), prefix)
            claims.relations.append(RelationClaim(kind, subject, obj, sentence, method))
            return
    match = _CONSISTS.match(body)
    if match is None:
        return
    whole = _at(sentence, match.start("s"), match.end("s"))
    for item in list_items(sentence, match.end(), len(body)):
        part = _without_article(item)
        claims.relations.append(
            RelationClaim("part-of", part, whole, sentence, "pattern-consists-of")
        )


def _object(sentence: Span, start: int, end: int, prefix: Prefix) -> Span:
    rest = _without_article(_at(sentence, start, end))
    text = rest.masked
    length = prefix(text)
    if length and _BOUNDARY.match(text[length:]):
        return Span(rest.doc, rest.start, rest.start + length)
    cut = _CLAUSE.search(text)
    return Span(rest.doc, rest.start, rest.start + (cut.start() if cut else len(text)))


def _aliases(sentence: Span, known: Known, claims: Claims) -> None:
    for match in _ALSO.finditer(sentence.masked):
        owner = _suffix_term(sentence, match.start(), known)
        if owner is None:
            continue
        alias = _at(sentence, match.start("a"), match.end("a"))
        claims.aliases.append(AliasClaim(_without_article(alias), owner, "pattern-also-called"))


def _suffix_term(sentence: Span, end: int, known: Known) -> Span | None:
    """The longest book term that ends right before ``end``."""
    head = sentence.text[:end]
    words = list(re.finditer(r"\S+", head))
    for count in range(min(_SUFFIX_WORDS, len(words)), 0, -1):
        start = words[-count].start()
        candidate = _at(sentence, start, end)
        if known(candidate.text):
            return candidate
    return None


def _at(sentence: Span, start: int, end: int) -> Span:
    return trimmed(sentence.doc, sentence.start + start, sentence.start + end)


def _without_article(span: Span) -> Span:
    match = _ARTICLE.match(span.text)
    if match is None:
        return span
    return Span(span.doc, span.start + match.end(), span.end)
