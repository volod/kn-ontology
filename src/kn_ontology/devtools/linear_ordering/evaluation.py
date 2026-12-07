"""Run the synthetic reading-order comparison and emit a reproducible JSON report."""

import sys

from pydantic import TypeAdapter

from kn_ontology.devtools.linear_ordering.fixtures import fixtures
from kn_ontology.devtools.linear_ordering.order import Comparison, compare
from kn_ontology.ontology.assemble import assemble_ontology


def report() -> bytes:
    comparisons = {
        name: compare(source, assemble_ontology(source, claims))
        for name, (source, claims) in fixtures()
    }
    return TypeAdapter(dict[str, Comparison]).dump_json(comparisons, indent=2) + b"\n"


if __name__ == "__main__":
    sys.stdout.buffer.write(report())
