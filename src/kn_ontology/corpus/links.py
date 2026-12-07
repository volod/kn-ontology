"""Scope Obsidian vault-root wikilinks to their nested book in a corpus."""

import re
from collections.abc import Callable
from functools import cache
from pathlib import Path

BOOKS_DIRNAME = "books"
CORPUS_GRAPH_FILENAME = "corpus-graph.json"
_WIKI_TARGET = re.compile(r"(?<=\[\[)([^\[\]|#\r\n]+)(?=[#|]|\]\])")


def book_folder(slug: str) -> str:
    return f"{BOOKS_DIRNAME}/{slug}"


def scope_wikis(book: Path, prefix: str) -> Callable[[str], str]:
    """Prefix targets present in the standalone book, including assets and metadata."""

    @cache
    def exists(target: str) -> bool:
        path = Path(target)
        return (
            not path.is_absolute()
            and ".." not in path.parts
            and ((book / target).is_file() or (book / f"{target}.md").is_file())
        )

    def scope(text: str) -> str:
        return _WIKI_TARGET.sub(
            lambda match: f"{prefix}/{match[0]}" if exists(match[0]) else match[0], text
        )

    return scope


def local_wikis(book: Path) -> Callable[[str], str] | None:
    """Check the real link namespace and expose its book-local form to vault validation."""
    if (
        book.parent.name != BOOKS_DIRNAME
        or not (book.parent.parent / CORPUS_GRAPH_FILENAME).is_file()
    ):
        return None
    prefix = book_folder(book.name)
    scope = scope_wikis(book, prefix)

    def local(text: str) -> str:
        if scope(text) != text:
            raise ValueError(f"nested book contains an unscoped wikilink: {book.name}")
        return _WIKI_TARGET.sub(lambda match: match[0].removeprefix(f"{prefix}/"), text)

    return local
