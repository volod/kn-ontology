"""A review store in a local folder, as a producer could keep its recorded verdicts."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class FolderReviewStore:
    """Records as files in one folder, each replaced atomically, behind a process-local lock."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()

    def read(self, name: str) -> bytes | None:
        path = self.root / name
        return path.read_bytes() if path.is_file() else None

    def write(self, name: str, text: str) -> None:
        data = text.encode("utf-8")
        if self.read(name) == data:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        staged = self.root / f".{name}.tmp"
        staged.write_bytes(data)
        staged.replace(self.root / name)

    @contextmanager
    def lock(self) -> Iterator[None]:
        with self._lock:
            yield
