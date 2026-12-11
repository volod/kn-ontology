"""Capture the public surface, catalogs, and planted outputs of the installed library.

The probe modules import only the standard library, product modules, and each other, so they also
capture a released install. In an environment that holds only that release and its runtime
dependencies, load this folder as the top-level ``compatibility`` package:

    python -I -c "$LAUNCHER" <path to src/kn_ontology/devtools> --out capture.json

with ``LAUNCHER`` set to the value of `LAUNCHER` below. The probe calls only interfaces the
baseline release already has; a capture of later behavior belongs in its own tests.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from kn_ontology.metadata import project_info

# Relative imports let a release install load these modules from a checkout as `compatibility`.
from .outputs import canonical_bytes, catalog, extensions, outputs
from .surface import surface

LAUNCHER = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from compatibility.probe import main; raise SystemExit(main(sys.argv[2:]))"
)


def capture() -> dict[str, object]:
    """Every compared fact as it reads back from JSON; ``identity`` names the install."""
    info = project_info()
    found = {
        "identity": {"version": info.version, "python": sys.version.split()[0]},
        "surface": surface(),
        "catalog": catalog(),
        "extensions": extensions(),
        "outputs": outputs(),
    }
    loaded: dict[str, object] = json.loads(canonical_bytes(found))
    return loaded


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write the capture here, not to standard output")
    destination = parser.parse_args(argv).out
    payload = canonical_bytes(capture())
    if destination is None:
        sys.stdout.buffer.write(payload)
        return 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
