"""Concept keys, printed-label checks, and the content keys built from them.

A concept key is the printed label after Unicode NFC, case folding, one dash and apostrophe form,
and collapsed whitespace. It is how the book's own apparatus names one term in two places; it is
not a semantic match. A content key is issued by `kn_ontology.keys` from the source checksum,
the printed label, and the sense: the digest of the sense's own printed definition. An inserted
definition therefore never takes an existing sense's key, and a label such as ``alpha#1`` never
meets sense 1 of ``alpha``.
"""

import re
import unicodedata

from kn_ontology.keys import version_digest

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


def sense_digest(definition: str | None) -> str:
    """The immutable discriminator of a sense: its printed definition, whitespace collapsed."""
    return version_digest(
        {} if definition is None else {"definition": " ".join(definition.split())}
    )
