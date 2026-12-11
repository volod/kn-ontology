"""The public surface of the installed product modules.

Each public name maps to its kind: a class with its members, constructor parameters, or enum
values; a function with its parameters; a type alias with any literal values; or a constant with
its JSON value. Names come from each module's source, so a name it only imports is not its own.
"""

import ast
import dataclasses
import importlib
import inspect
import pkgutil
import re
from collections.abc import Callable
from enum import Enum
from pathlib import Path, PurePath
from types import ModuleType
from typing import Literal, TypeAliasType, get_args, get_origin

PACKAGE = "kn_ontology"
# Repository checks ship in the wheel but are not part of the consumer surface.
INTERNAL_PACKAGES = (f"{PACKAGE}.devtools",)


def surface() -> dict[str, dict[str, object]]:
    """Each product module's public names: kind, call parameters, and literal values."""
    package = importlib.import_module(PACKAGE)
    names = [PACKAGE, *(row.name for row in pkgutil.walk_packages(package.__path__, PACKAGE + "."))]
    modules = [name for name in names if not name.startswith(INTERNAL_PACKAGES)]
    return {name: _module_surface(importlib.import_module(name)) for name in sorted(modules)}


def _module_surface(module: ModuleType) -> dict[str, object]:
    tree = ast.parse(Path(str(module.__file__)).read_text(encoding="utf-8"))
    names = set(getattr(module, "__all__", ()))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.TypeAlias):
            names.add(node.name.id)
    public = sorted(name for name in names if not name.startswith("_") and hasattr(module, name))
    return {name: _describe(getattr(module, name)) for name in public}


def _describe(value: object) -> dict[str, object]:
    if inspect.isclass(value):
        return _class(value)
    if inspect.isroutine(value):
        return {"kind": "function", "parameters": _parameters(value)}
    if get_origin(value) is Literal:
        return {"kind": "alias", "literal": [_plain(item) for item in get_args(value)]}
    if get_origin(value) is not None or isinstance(value, TypeAliasType):
        return {"kind": "alias"}
    return {"kind": "constant", "value": _plain(value)}


def _class(found: type) -> dict[str, object]:
    foreign = [dir(base) for base in found.__mro__ if not base.__module__.startswith(PACKAGE)]
    members = {name for name in dir(found) if not name.startswith("_")}
    members = members.difference(*foreign) | set(getattr(found, "model_fields", {}))
    description: dict[str, object] = {"kind": "class", "members": sorted(members)}
    if issubclass(found, Enum):
        description["values"] = {row.name: _plain(row.value) for row in found}
    elif _owns_constructor(found):
        description["parameters"] = _parameters(found)
    return description


def _owns_constructor(found: type) -> bool:
    owner = getattr(getattr(found, "__init__", None), "__module__", None) or ""
    return (
        dataclasses.is_dataclass(found)
        or hasattr(found, "model_fields")
        or (owner.startswith(PACKAGE))
    )


def _parameters(target: Callable[..., object]) -> list[str] | None:
    """``KIND:name`` per parameter, ending in ``=`` with a default; None for an opaque builtin."""
    try:
        signature = inspect.signature(target)
    except (TypeError, ValueError):
        return None
    return [
        f"{row.kind.name}:{row.name}" + ("=" if row.default is not inspect.Parameter.empty else "")
        for row in signature.parameters.values()
    ]


def _plain(value: object) -> object:
    """The JSON value of a constant. A subclass such as an RDF URI becomes its plain base, which
    is what the same value reads back as from a baseline file."""
    if isinstance(value, Enum):
        return _plain(value.value)
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return str(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    return _plain_object(value)


def _plain_object(value: object) -> object:
    if isinstance(value, PurePath):
        return value.as_posix()
    if isinstance(value, re.Pattern):
        return {"pattern": value.pattern}
    if isinstance(value, tuple | list):
        return [_plain(item) for item in value]
    if isinstance(value, set | frozenset):
        return sorted((_plain(item) for item in value), key=repr)
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in sorted(value.items(), key=repr)}
    return {"type": f"{type(value).__module__}.{type(value).__qualname__}"}
