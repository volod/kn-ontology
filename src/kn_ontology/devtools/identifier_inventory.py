"""Audit allocating expressions and contract fields, including legacy helper consumers."""

import ast
import re
from collections import Counter
from pathlib import Path

# Pin calls to old producer helpers as well as primitives. A new caller is a new allowance.
_PRIMITIVE = re.compile(
    r"(?:sha\d+|sha3_\d+|blake\w+|md5|shake_\d+|uuid\d*|UUID|hash|crc32|file_digest|new|"
    r"hexdigest|digest|canonical_digest|_digest|_derived|\w+_id|_pack|_spec_digest|payload_target|content_sha256)"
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


def check(package: Path, inventory: Path) -> list[str]:
    allowed: Counter[str] = Counter()
    for row in inventory.read_text(encoding="ascii").splitlines()[1:]:
        site, count, role, disposition = row.split("\t")
        if site in allowed or not role or not disposition or int(count) < 1:
            raise ValueError(f"invalid identifier declaration: {site}")
        allowed[site] = int(count)
    actual = scan(package)
    return [
        f"{site}: expected {allowed[site]}, found {actual[site]}"
        for site in sorted(actual.keys() | allowed.keys())
        if actual[site] != allowed[site]
    ]
