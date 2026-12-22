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
        "from somewhere import version_digest as digest_key\nkey=digest_key({})",
        "def new_id(data): return data",
        "class Undeclared: new_id:str",
        "value = graph_id('new', text)",
        "from kn_ontology.keys import issue\nkey=issue('c', fields)",
        "from kn_ontology.keys import version_digest\nvalue=version_digest(data)",
        "import hashlib\nvalue=hashlib.new('sha256',data)",
    ],
)
def test_unregistered(tmp_path, code):
    directory = tmp_path / "contracts"
    directory.mkdir()
    (directory / "rogue.py").write_text(code)
    assert scan(tmp_path)


def test_same_site_repeated(tmp_path):
    directory = tmp_path / "keys"
    directory.mkdir()
    (directory / "_digests.py").write_text(
        "def version_digest():\n    return hashlib.sha256(a),hashlib.sha256(b)"
    )
    found = check(tmp_path, INVENTORY)
    assert "keys/_digests:version_digest sha256: expected 1, found 2" in found


def test_no_identity_is_hashed_outside_the_key_module(tmp_path):
    rows = INVENTORY.read_text(encoding="ascii").splitlines()
    hashed = next(row for row in rows if row.startswith("snapshot/build:source_revision sha256"))
    planted = [*rows, ""]
    planted[rows.index(hashed)] = hashed.replace("integrity digest", "content key")
    inventory = tmp_path / "inventory.tsv"
    inventory.write_text("\n".join(planted), encoding="ascii")
    assert "hashes a content key outside the key module" in "\n".join(check(PACKAGE, inventory))


def test_transitional_dispositions_are_refused(tmp_path):
    rows = INVENTORY.read_text(encoding="ascii").splitlines()
    planted = [rows[0], rows[1].rsplit("\t", 1)[0] + "\trederive", *rows[2:]]
    inventory = tmp_path / "inventory.tsv"
    inventory.write_text("\n".join(planted) + "\n", encoding="ascii")
    assert any("no 3.0.0 disposition" in row for row in check(PACKAGE, inventory))
