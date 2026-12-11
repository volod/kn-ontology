# kn-ontology

Typed Python library for building evidence-grounded ontologies and knowledge graphs
from source text, with SKOS taxonomy alignment and cross-source concept linking.

## Install and try

Requires Python 3.12 or newer. Install from this repository with a specific commit or tag pinned
in the Git URL.

```sh
python -m pip install "kn-ontology @ git+https://github.com/volod/kn-ontology@<ref>"
```

```python
from kn_ontology.ontology.assemble import assemble_ontology
from kn_ontology.testing import planted_source

source, claims = planted_source()
record = assemble_ontology(source, claims)
print([concept.label for concept in record.concepts])
```

Use [the library interface](docs/impl/current/product-core.md) to supply your own evidence
documents and claims. The [contract catalog](src/kn_ontology/contracts/catalog.py) exposes the
five versioned [JSON schemas](docs/impl/current/product-core.md#evidence-and-contracts).
Releases keep that default catalog and its outputs compatible and add record families only as
[explicit extensions](docs/impl/current/product-core.md#release-compatibility).

## Develop

```sh
make bootstrap
make doctor
make run
make ci
```

See the [development guide](docs/guide/development.md), [specification](docs/design/spec.md), and
[implementation plan](docs/impl/plan.md).
