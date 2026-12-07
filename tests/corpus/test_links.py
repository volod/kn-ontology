from pathlib import Path

import pytest

from kn_ontology.corpus.links import (
    CORPUS_GRAPH_FILENAME,
    book_folder,
    local_wikis,
    scope_wikis,
)


def test_corpus_links_round_trip_with_anchors_display_labels_and_assets(tmp_path: Path) -> None:
    prefix = book_folder("pulse")
    book = tmp_path / prefix
    book.mkdir(parents=True)
    (book / "source.md").touch()
    (book / "figure.png").touch()
    assert local_wikis(book) is None
    (tmp_path / CORPUS_GRAPH_FILENAME).touch()
    (book.parent / "elsewhere.md").touch()

    original = (
        "[[source#^evidence|the source]] ![[figure.png]] [[unknown]] "
        "[[../elsewhere]] [[/source]] [[#^here]]"
    )
    nested = scope_wikis(book, prefix)(original)
    assert nested == (
        "[[books/pulse/source#^evidence|the source]] ![[books/pulse/figure.png]] [[unknown]] "
        "[[../elsewhere]] [[/source]] [[#^here]]"
    )
    local = local_wikis(book)
    assert local is not None and local(nested) == original
    with pytest.raises(ValueError, match="unscoped wikilink"):
        local(original)
    assert local_wikis(tmp_path / "pulse") is None
