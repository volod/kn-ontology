"""What the profile checks read from a producer's rendered vault, and what they report."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class VaultNote(Protocol):
    """One Markdown file of a rendered vault, as the producer's validator read it."""

    @property
    def rel(self) -> str:
        """The path below the vault root."""
        ...

    @property
    def path(self) -> Path: ...

    @property
    def body(self) -> str:
        """The text after the front matter."""
        ...

    @property
    def text(self) -> str | None:
        """The whole file when the producer rewrote it in memory, else None."""
        ...


@dataclass(frozen=True, slots=True)
class Finding:
    """One refused check. ``file`` is the note or record that failed it."""

    check: str
    file: str
    detail: str


@dataclass(frozen=True, slots=True)
class RenderedVault:
    """A rendered vault, the profile its manifest names, and the source it was rendered from.

    ``manifest`` is the producer's manifest file, named when the profile is missing or unknown.
    """

    root: Path
    profile: object
    manifest: str
    source_sha256: str
    book: str
    docs: Sequence[VaultNote]
