import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from typethon.middle.limits import Limit, Limited, Param
from typethon.middle.types import Type
from typethon.syntax.astutil import all_placed
from typethon.syntax.import_forms import mark_parameters
from typethon.syntax.scopes import hide_locals
from typethon.syntax.walk import walk

MADE = "ttw__"
PREFIX = "$native_"
HIDDEN = f"{MADE}native_"
COPIED = f"{PREFIX}copy"
COUNTED = f"{PREFIX}counted"
RENAMED = ("id", "name", "arg", "attr", "asname")


@dataclass(frozen=True)
class Native:
    params: tuple[Type, ...]
    result: Type
    c: str
    includes: tuple[str, ...] = ()
    limits: tuple[Limit | None, ...] = ()


Natives = Mapping[str, tuple[Native, ...]]
Signatures = Mapping[str, tuple[tuple[Param, ...], Type]]


def native(params: tuple[Param, ...], result: Type, c: str, includes: tuple[str, ...] = ()) -> Native:
    types = tuple(p.type if isinstance(p, Limited) else p for p in params)
    return Native(types, result, c, includes, tuple(p.limit if isinstance(p, Limited) else None for p in params))


def native_table(signatures: Signatures, includes: tuple[str, ...] = ()) -> Natives:
    return {name: (native(params, result, f"tt_{name}", includes),) for name, (params, result) in signatures.items()}


def lookup(natives: Natives, name: str, types: Sequence[Type]) -> Native | None:
    return next((native for native in natives.get(name, ()) if native.params == tuple(types)), None)


def made_name(name: str) -> str:
    return "$" + name[len(MADE) :] if name.startswith(MADE) else name


def renamed(node: ast.AST) -> None:
    for attribute in RENAMED:
        value = getattr(node, attribute, None)
        if isinstance(value, str):
            setattr(node, attribute, made_name(value))


def built(source: str, at: ast.AST) -> list[ast.stmt]:
    tree = ast.parse(source)
    for node in walk(tree):
        renamed(node)
    hide_locals(tree)
    mark_parameters(tree)
    return all_placed(tree, at)


def indented(texts: list[str], depth: int = 1) -> list[str]:
    return ["    " * depth + line if line else line for text in texts for line in text.split("\n")]


@dataclass(frozen=True)
class Library:
    exports: Mapping[str, str]
    modules: Mapping[str, str]
    needs: tuple[str, ...]
