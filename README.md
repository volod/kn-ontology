# kn-ontology

Typed Python library for building evidence-grounded ontologies and knowledge graphs
from source text, with SKOS taxonomy alignment and cross-source concept linking. Producers can
also record replayable source snapshots, open exact evidence, validate qualified statements
against domain profiles, and search, map, and check the coverage of their passages.

## Install and try

Requires Python 3.12 or newer. Install a release by pinning its tag in the Git URL. The current
release is `3.1.0`, tagged `v3.1.0`; the [release notes](docs/release-notes.md) list every
release and its record families.

```sh
python -m pip install "kn-ontology @ git+https://github.com/volod/kn-ontology@v3.1.0"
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
Releases within a major version keep that default catalog and its outputs compatible and add
record families only as
[explicit extensions](docs/impl/current/product-core.md#release-compatibility). Every record
identifier is a typed [content key](docs/impl/current/product-core.md#content-keys) that a
reader can verify from the record's identifying fields.

The opt-in interfaces cover [source snapshots](docs/impl/current/source-snapshots.md),
[evidence anchors](docs/impl/current/evidence-anchors.md),
[domain profiles and statements](docs/impl/current/domain-profiles.md), the
[passage index](docs/impl/current/passage-index.md),
[knowledge maps](docs/impl/current/knowledge-maps.md), and
[coverage profiles](docs/impl/current/coverage-profiles.md). The
[current implementation](docs/impl/current.md) indexes every area, including the producer pilots.

## Develop

```sh
make bootstrap
make doctor
make run
make ci
```

See the [development guide](docs/guide/development.md), [specification](docs/design/spec.md), and
[implementation plan](docs/impl/plan.md).
