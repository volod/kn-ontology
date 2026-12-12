"""A deterministic lexical index over a producer's admitted passage catalog."""

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass

from kn_ontology.contracts.passages import Passage, PassageAlias, PassageCatalog, PassageDiagnostic
from kn_ontology.contracts.snapshot import Completeness
from kn_ontology.ontology.terms import concept_key

DEFAULT_LIMIT = 10
# Invisible format characters, such as a soft hyphen, sit inside a word. A zero-width space is
# also a format character, but it marks a word boundary.
_FORMAT = "Cf"
_WORD_BREAK = "\u200b"


@dataclass(frozen=True, slots=True)
class AliasMatch:
    alias: PassageAlias
    terms: tuple[str, ...]
    exact: bool


@dataclass(frozen=True, slots=True)
class PassageHit:
    passage: Passage
    text_terms: tuple[str, ...]
    text_phrase: bool
    matched_aliases: tuple[AliasMatch, ...]
    matched_term_count: int


@dataclass(frozen=True, slots=True)
class PassageSearchResult:
    hits: tuple[PassageHit, ...]
    total: int
    passage_count: int
    source_count: int
    completeness: Completeness
    diagnostics: tuple[PassageDiagnostic, ...]


@dataclass(frozen=True, slots=True)
class _IndexedPassage:
    passage: Passage
    text: tuple[str, ...]
    aliases: tuple[tuple[PassageAlias, tuple[str, ...]], ...]

    @classmethod
    def tokenize(cls, passage: Passage) -> "_IndexedPassage":
        return cls(
            passage,
            _words(passage.text),
            tuple((alias, _words(alias.label)) for alias in passage.aliases),
        )

    def terms(self) -> set[str]:
        terms = set(self.text)
        for _, tokens in self.aliases:
            terms.update(tokens)
        return terms

    def match(self, phrase: tuple[str, ...], terms: set[str]) -> PassageHit:
        text_terms = tuple(sorted(terms.intersection(self.text)))
        aliases = tuple(
            AliasMatch(alias, tuple(sorted(overlap)), tokens == phrase)
            for alias, tokens in self.aliases
            if (overlap := terms.intersection(tokens))
        )
        matched = set(text_terms).union(*(alias.terms for alias in aliases))
        return PassageHit(
            self.passage, text_terms, _contains(self.text, phrase), aliases, len(matched)
        )


@dataclass(frozen=True, slots=True)
class _Scope:
    sources: Collection[str] | None
    languages: Collection[str] | None

    def includes(self, source: str | None, language: str | None) -> bool:
        return (self.sources is None or source is None or source in self.sources) and (
            self.languages is None or language is None or language.casefold() in self.languages
        )


class PassageIndex:
    """An in-memory inverted index and scope totals derived from a passage catalog."""

    def __init__(self, catalog: PassageCatalog) -> None:
        self.catalog = catalog
        self._entries: list[_IndexedPassage] = []
        self._postings: dict[str, set[int]] = defaultdict(set)
        self._counts: Counter[tuple[str, str]] = Counter()
        for partition in catalog.partitions:
            for passage in partition.passages:
                entry = _IndexedPassage.tokenize(passage)
                for term in entry.terms():
                    self._postings[term].add(len(self._entries))
                self._entries.append(entry)
                self._counts[partition.source_id, passage.language.casefold()] += 1

    def search(
        self,
        query: str,
        *,
        source_ids: Collection[str] | None = None,
        languages: Collection[str] | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> PassageSearchResult:
        """Rank matching passages and count all matches within the requested source and language."""
        if limit < 0:
            raise ValueError("search limit must be nonnegative")
        scope = _Scope(
            None if source_ids is None else frozenset(source_ids),
            None if languages is None else frozenset(language.casefold() for language in languages),
        )
        phrase = _words(query)
        hits = self._matches(phrase, scope)
        diagnostics = tuple(
            row for row in self.catalog.diagnostics if scope.includes(row.source_id, row.language)
        )
        counts = self._scope_counts(scope)
        return PassageSearchResult(
            hits=tuple(hits[:limit]),
            total=len(hits),
            passage_count=sum(counts.values()),
            source_count=len(counts),
            completeness="partial" if diagnostics else self.catalog.declared_completeness,
            diagnostics=diagnostics,
        )

    def _matches(self, phrase: tuple[str, ...], scope: _Scope) -> list[PassageHit]:
        terms = set(phrase)
        candidates: set[int] = set()
        for term in terms:
            candidates.update(self._postings.get(term, ()))
        matches: list[PassageHit] = []
        for index in candidates:
            row = self._entries[index]
            if scope.includes(row.passage.reference.source_id, row.passage.language):
                matches.append(row.match(phrase, terms))
        return sorted(matches, key=_rank)

    def _scope_counts(self, scope: _Scope) -> Counter[str]:
        counts: Counter[str] = Counter()
        for (source, language), count in self._counts.items():
            if scope.includes(source, language):
                counts[source] += count
        return counts


def _words(text: str) -> tuple[str, ...]:
    """Keep combining marks attached to the letter or digit they modify.

    Invisible format characters inside a word, such as a soft hyphen that a PDF text layer
    keeps, are skipped. A zero-width space still separates words.
    """
    words: list[str] = []
    token: list[str] = []
    for char in concept_key(text):
        category = unicodedata.category(char)
        if category == _FORMAT and char != _WORD_BREAK:
            continue
        if char.isalnum() or (token and category.startswith("M")):
            token.append(char)
        elif token:
            words.append("".join(token))
            token.clear()
    if token:
        words.append("".join(token))
    return tuple(words)


def _contains(text: tuple[str, ...], phrase: tuple[str, ...]) -> bool:
    width = len(phrase)
    return any(text[offset : offset + width] == phrase for offset in range(len(text) - width + 1))


def _rank(hit: PassageHit) -> tuple[int, int, int, int, str, int]:
    return (
        -hit.matched_term_count,
        -int(any(alias.exact for alias in hit.matched_aliases)),
        -int(hit.text_phrase),
        -len(hit.text_terms),
        hit.passage.reference.source_id,
        hit.passage.ordinal,
    )
