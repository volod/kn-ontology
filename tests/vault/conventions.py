import re

from kn_ontology.contracts.ontology import IndexLocator


class MarkdownConventions:
    home_note = "Home.md"

    def slug(self, text: str) -> str:
        return re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")

    def shown(self, text: str) -> str:
        return text

    def page_label(self, pdf_page: int) -> str:
        return str(pdf_page)

    def index_place(self, locator: IndexLocator, up: str) -> str:
        return f"{up}page {locator.printed}"
