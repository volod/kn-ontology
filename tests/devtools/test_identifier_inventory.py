from pathlib import Path

import pytest

from kn_ontology.devtools.identifier_inventory import check, scan

ROOT = Path(__file__).parents[2]
INVENTORY = ROOT / "tests/keys/inventory.tsv"
PACKAGE = ROOT / "src/kn_ontology"


def test_inventory():
    assert check(PACKAGE, INVENTORY) == []


@pytest.mark.parametrize(
    "code",
    [
        "from hashlib import sha256 as make\nvalue=make(data)",
        "import hashlib as h\nbuild=h.sha256\nkey=build(value)",
        "import uuid\nvalue=uuid.uuid5(scope,name)",
        "from somewhere import canonical_digest as digest_key\nkey=digest_key({})",
        "def new_id(data): return data",
        "class Undeclared: new_id:str",
        "value = graph_id('new', text)",
        "import hashlib\nvalue=hashlib.new('sha256',data)",
    ],
)
def test_unregistered(tmp_path, code):
    directory = tmp_path / "contracts"
    directory.mkdir()
    (directory / "rogue.py").write_text(code)
    assert scan(tmp_path)


def test_same_site_repeated(tmp_path):
    directory = tmp_path / "ontology"
    directory.mkdir()
    (directory / "terms.py").write_text(
        "def _digest():\n    return hashlib.sha256(a),hashlib.sha256(b)"
    )
    assert "ontology/terms:_digest sha256: expected 1, found 2" in check(tmp_path, INVENTORY)
