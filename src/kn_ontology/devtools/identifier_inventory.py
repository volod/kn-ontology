"""Audit allocating expressions and contract fields against the declared identifier inventory.

Every site has one declared role and a 3.0.0 disposition: ``registered`` for a key issued through
a registered recipe of the key module, ``keep`` for a digest, locator or logical identifier whose
form stays, and ``native`` for a producer-native identifier. A hash primitive outside the key
module may only compute an integrity digest of exact bytes.
"""

import ast
import re
from collections import Counter
from pathlib import Path

# Pin hash primitives, key-module derivations and identifier helpers. A new caller is a new site.
_HASH = re.compile(
    r"(?:sha\d+|sha3_\d+|blake\w+|md5|shake_\d+|crc32|file_digest|new|hexdigest|digest)"
)
_PRIMITIVE = re.compile(
    rf"(?:{_HASH.pattern}|uuid\d*|UUID|hash|_pack|issue|identify|check_key|\w+_identity|"
    r"version_digest|text_digest|name_digest|\w+_id|content_sha256)"
)
_IDENTIFIER = re.compile(
    r"(?:.*_(?:ids?|key|digest|sha256|iri)|id|key|anchor|sha256|target|iri|path|locators?|"
    r"collection|selector|artifact|slug|name|field|stream|tags|members|references|evidence|"
    r"decisions|statements|candidates|subject|object|superseded_by)"
)


class _Scan(ast.NodeVisitor):
    def __init__(self, path: str, tree: ast.Module) -> None:
        self.path = path
        self.calls: Counter[str] = Counter()
        self.scope = "module"
        self.owner = ""
        self.aliases = {
            n.asname: n.name for n in ast.walk(tree) if isinstance(n, ast.alias) and n.asname
        }
        self.visit(tree)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        text = ast.unparse(node)
        if ".md" in text or any(fragment in text for fragment in ("_NS}", "IRI}", "review-")):
            self.calls[f"{self.path}:{self.scope} rendered"] += 1
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        before = self.scope
        self.scope = self.owner + node.name
        if _IDENTIFIER.fullmatch(node.name):
            self.calls[self.path + ":" + self.scope + " definition"] += 1
        self.generic_visit(node)
        self.scope = before

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        before = self.owner
        self.owner = node.name + "."
        self.generic_visit(node)
        self.owner = before

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if (
            isinstance(node.target, ast.Name)
            and _IDENTIFIER.fullmatch(node.target.id)
            and (
                self.path.startswith("contracts/")
                or node.target.id.endswith(("_id", "_key", "_sha256", "_digest"))
            )
        ):
            self.calls[self.path + " field " + self.owner + node.target.id] += 1
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if isinstance(node.value, ast.Attribute | ast.Name):
            name = ast.unparse(node.value).split(".")[-1]
            if _PRIMITIVE.fullmatch(name):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.aliases[target.id] = name
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = ast.unparse(node.func).split(".")[-1]
        name = self.aliases.get(name, name)
        if _PRIMITIVE.fullmatch(name):
            self.calls[f"{self.path}:{self.scope} {name}"] += 1
        self.generic_visit(node)


def scan(package: Path) -> Counter[str]:
    result: Counter[str] = Counter()
    for path in package.rglob("*.py"):
        relative = path.relative_to(package)
        if relative.parts[0] == "devtools":
            continue
        result.update(
            _Scan(
                relative.with_suffix("").as_posix(), ast.parse(path.read_text(encoding="utf8"))
            ).calls
        )
    return result


DISPOSITIONS = frozenset({"registered", "keep", "native"})
INTEGRITY = "integrity digest"
KEY_MODULE = "keys/"


def check(package: Path, inventory: Path) -> list[str]:
    allowed: Counter[str] = Counter()
    findings: list[str] = []
    for row in inventory.read_text(encoding="ascii").splitlines()[1:]:
        site, count, role, disposition = row.split("\t")
        if site in allowed or not role or not disposition or int(count) < 1:
            raise ValueError(f"invalid identifier declaration: {site}")
        if not set(disposition.split(", ")) <= DISPOSITIONS:
            findings.append(f"{site}: disposition {disposition!r} is no 3.0.0 disposition")
        call = site.rsplit(" ", 1)[1]
        if _HASH.fullmatch(call) and not site.startswith(KEY_MODULE) and role != INTEGRITY:
            findings.append(f"{site}: hashes a {role} outside the key module")
        allowed[site] = int(count)
    actual = scan(package)
    return findings + [
        f"{site}: expected {allowed[site]}, found {actual[site]}"
        for site in sorted(actual.keys() | allowed.keys())
        if actual[site] != allowed[site]
    ]
