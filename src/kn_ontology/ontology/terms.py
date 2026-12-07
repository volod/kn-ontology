"""Concept keys, printed-label checks, and the stable ids built from them.

A key is the printed label after Unicode NFC, case folding, one dash and apostrophe form, and
collapsed whitespace. It is how the book's own apparatus names one term in two places; it is not
a semantic match. An id is a function of the source checksum and the key, so a concept keeps its
id across a resume, a re-render, and a correction elsewhere in the book.
"""

import hashlib
import re
import unicodedata

_ID_WIDTH = 16
_DASHES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-"})
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})
_ARTICLE = re.compile(r"(?i)^(?:a|an|the)\s+")
_EDGE = " \t\r\n,.;:"
# A printed label is a short noun phrase: at most this many words, and no sentence inside it.
MAX_LABEL_WORDS = 8
MIN_LABEL_LETTERS = 2
_SENTENCE = re.compile(r"[.!?]\s|[!?]$")
# Markup a printed term never holds: brackets, braces, pipes, a dot leader. A producer's
# unresolved-reading token opens with a brace, so a label holding one is refused here too.
_MARKUP = re.compile(r"[\[\]{}|<>]|\.{2,}")


def concept_key(label: str) -> str:
    """The key two printed occurrences of one term share."""
    text = unicodedata.normalize("NFC", label).translate(_DASHES).translate(_QUOTES)
    return " ".join(text.casefold().split()).strip(_EDGE)


def phrase_key(phrase: str) -> str:
    """The key of a phrase read from running text: a leading article is not part of the term."""
    return concept_key(_ARTICLE.sub("", phrase.strip()))


def singular_key(key: str) -> str | None:
    """A conservative singular of the last word, or none when the key is not a plain plural."""
    head, _, last = key.rpartition(" ")
    if len(last) <= 3 or not last.endswith("s") or last.endswith(("ss", "us", "is")):
        return None
    stem = last[:-1]
    return f"{head} {stem}" if head else stem


def is_label(text: str) -> bool:
    """A term the book prints: letters, a few words, no sentence and no marker inside."""
    stripped = text.strip()
    if not stripped or _MARKUP.search(stripped):
        return False
    if len(re.findall(r"[^\W\d_]", stripped)) < MIN_LABEL_LETTERS:
        return False
    if len(stripped.split()) > MAX_LABEL_WORDS:
        return False
    return _SENTENCE.search(stripped) is None


def concept_id(source_sha256: str, key: str) -> str:
    """``c-`` plus a digest of the source checksum and the concept key."""
    return "c-" + _digest(source_sha256, key)


def relationship_id(source_sha256: str, kind: str, subject: str, obj: str) -> str:
    return "r-" + _digest(source_sha256, kind, subject, obj)


def proposal_id(source_sha256: str, *parts: str) -> str:
    return "q-" + _digest(source_sha256, *parts)


def _digest(*parts: str) -> str:
    joined = "\x00".join(parts).encode("utf-8")
    return hashlib.sha256(joined).hexdigest()[:_ID_WIDTH]
