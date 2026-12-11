"""Vault navigation to the native scheme, pinned schemes, and their mapping review."""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from posixpath import relpath

from kn_ontology.contracts.taxonomy import BookTaxonomyMappings, TaxonomyMapping
from kn_ontology.graph.terms import graph_id
from kn_ontology.layout import MAPPINGS_RELATIVE
from kn_ontology.port import VaultConventions
from kn_ontology.vault.metadata import (
    MAPPING_REVIEW,
    NATIVE_HUB,
    Properties,
    ascii_markdown,
    cited,
    evidence_links,
    front_matter,
    wiki,
)
from kn_ontology.vault.notes import CONCEPTS_HUB, note_text

NATIVE_TITLE = "Native taxonomy"
REVIEW_TITLE = "Taxonomy mapping review"
SCHEME_TITLE = "Reference taxonomy"


@dataclass(slots=True)
class VaultTaxonomy:
    """Scheme and reference file paths and the accepted links between notes."""

    alignment: BookTaxonomyMappings | None
    concepts: dict[str, str]
    vault: VaultConventions
    schemes: dict[str, str] = field(init=False)
    references: dict[tuple[str, str], str] = field(init=False)
    accepted: dict[str, list[TaxonomyMapping]] = field(init=False)

    def __post_init__(self) -> None:
        self.schemes = {}
        self.references = {}
        self.accepted = defaultdict(list)
        if self.alignment is None:
            return
        for scheme in self.alignment.schemes:
            name = self._name("scheme", scheme.scheme_id, scheme.scheme_id)
            self.schemes[scheme.scheme_id] = f"taxonomy/{name}/index.md"
        for row in self.alignment.mappings:
            if row.state == "accepted":
                self._accept(row)

    def _accept(self, row: TaxonomyMapping) -> None:
        folder = PurePosixPath(self.schemes[row.scheme_id]).parent
        name = self._name("reference", row.reference_label, row.scheme_id, row.reference_id)
        self.references.setdefault(_key(row), f"{folder}/{name}.md")
        self.accepted[row.concept_id].append(row)

    def _name(self, kind: str, label: str, *identity: str) -> str:
        digest = graph_id(kind, *identity).split(":")[1]
        return f"{kind}-{self.vault.slug(label) or kind}-{digest}"

    def link(self, row: TaxonomyMapping) -> str:
        return wiki(self.references[_key(row)])

    def notes(
        self, book: str, tags: dict[str, list[str]], *, citation: str | None = None
    ) -> dict[str, str]:
        """Every taxonomy note; each names the source ``citation`` when the producer gives one."""
        notes = {NATIVE_HUB: _native(book, self.schemes, tags, citation)}
        if self.alignment is None:
            return notes
        review = [
            f"[Contents]({_relative(MAPPING_REVIEW, self.vault.home_note)})",
            "",
            f"# {REVIEW_TITLE}",
            "",
            f"[Mapping record]({_relative(MAPPING_REVIEW, MAPPINGS_RELATIVE)})",
            "",
        ]
        rows: dict[tuple[str, str], list[TaxonomyMapping]] = defaultdict(list)
        for row in self.alignment.mappings:
            if row.state == "accepted":
                rows[_key(row)].append(row)
            review.append(self._review_line(row))
        props: Properties = {"bocr_kind": "mapping_review", "book": book}
        notes[MAPPING_REVIEW] = front_matter(cited(props, REVIEW_TITLE, citation))
        notes[MAPPING_REVIEW] += ascii_markdown("\n".join(review) + "\n")
        self._add_schemes(book, tags, notes, citation)
        for key, group in rows.items():
            path = self.references[key]
            notes[path] = self._reference(path, group, book, tags.get(path, []), citation)
        return notes

    def _add_schemes(
        self,
        book: str,
        tags: dict[str, list[str]],
        notes: dict[str, str],
        citation: str | None,
    ) -> None:
        assert self.alignment is not None
        by_scheme: dict[str, list[str]] = defaultdict(list)
        for (scheme_id, _), path in self.references.items():
            by_scheme[scheme_id].append(path)
        for scheme in self.alignment.schemes:
            path = self.schemes[scheme.scheme_id]
            props: Properties = {
                "bocr_kind": "taxonomy_scheme",
                "book": book,
                "scheme": scheme.scheme_id,
                "publisher": scheme.publisher,
                "edition": scheme.edition,
                "verification": scheme.verification,
                "sha256": scheme.sha256,
            }
            if path in tags:
                props["tags"] = tags[path]
            body = [
                f"# {SCHEME_TITLE}",
                "",
                f"{note_text(scheme.publisher)} ({note_text(scheme.edition)})",
                "",
                f"[Mapping review]({_relative(path, MAPPING_REVIEW)})",
                "",
                *(f"- {wiki(target)}" for target in sorted(by_scheme[scheme.scheme_id])),
            ]
            notes[path] = front_matter(cited(props, SCHEME_TITLE, citation))
            notes[path] += ascii_markdown("\n".join(body) + "\n")

    def _reference(
        self,
        path: str,
        rows: list[TaxonomyMapping],
        book: str,
        tags: list[str],
        citation: str | None,
    ) -> str:
        first = rows[0]
        links = sorted({wiki(self.concepts[row.concept_id]) for row in rows})
        props: Properties = {
            "bocr_kind": "reference_concept",
            "book": book,
            "scheme": first.scheme_id,
            "reference_id": first.reference_id,
            "source_concepts": links,
            "evidence": evidence_links([span for row in rows for span in row.evidence]),
        }
        if tags:
            props["tags"] = tags
        hub = _relative(path, self.schemes[first.scheme_id])
        body = [
            f"# {note_text(first.reference_label)}",
            "",
            f"[Taxonomy scheme]({hub})",
            "",
            *(f"- {link}" for link in links),
        ]
        props = cited(props, first.reference_label, citation)
        return front_matter(props) + ascii_markdown("\n".join(body) + "\n")

    def _review_line(self, row: TaxonomyMapping) -> str:
        concept = wiki(self.concepts[row.concept_id])
        link = f" {self.link(row)}" if row.state == "accepted" else ""
        evidence = ", ".join(evidence_links(row.evidence))
        return (
            f"- {row.state} {row.kind} {concept} -> {note_text(row.reference_label)}"
            f"{link} ({note_text(row.scheme_id)}) -- {evidence}"
        )


def _native(
    book: str, schemes: dict[str, str], tags: dict[str, list[str]], citation: str | None
) -> str:
    props: Properties = {
        "bocr_kind": "taxonomy_scheme",
        "book": book,
        "scheme": "native",
        "verification": "unverified",
    }
    if NATIVE_HUB in tags:
        props["tags"] = tags[NATIVE_HUB]
    link = _relative(NATIVE_HUB, CONCEPTS_HUB)
    body = [f"# {NATIVE_TITLE}", "", f"[Book concepts]({link})", ""]
    body.extend(f"- {wiki(path)}" for path in schemes.values())
    return front_matter(cited(props, NATIVE_TITLE, citation)) + "\n".join(body) + "\n"


def _key(row: TaxonomyMapping) -> tuple[str, str]:
    return row.scheme_id, row.reference_id


def _relative(source: str, target: str) -> str:
    return relpath(target, PurePosixPath(source).parent)
