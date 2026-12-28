import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from typethon.middle.limits import Kept, Limit, Limited, Param, Passed, Result, Waits
from typethon.middle.types import Type
from typethon.syntax.astutil import all_placed
from typethon.syntax.import_forms import mark_parameters
from typethon.syntax.made_names import MADE, parsed
from typethon.syntax.scopes import hide_locals

PREFIX = "$native_"
HIDDEN = f"{MADE}native_"
COPIED = f"{PREFIX}copy"
COUNTED = f"{PREFIX}counted"
UNPACKED = f"{PREFIX}unpacked"


@dataclass(frozen=True)
class Native:
    params: tuple[Type, ...]
    result: Type
    c: str
    includes: tuple[str, ...] = ()
    limits: tuple[Limit | None, ...] = ()
    passed: frozenset[int] = frozenset()
    kept: frozenset[int] = frozenset()
    waits: bool = False


Natives = Mapping[str, tuple[Native, ...]]
Signatures = Mapping[str, tuple[tuple[Param, ...], Result]]


def positions(params: tuple[Param, ...], kind: type) -> frozenset[int]:
    return frozenset(i for i, p in enumerate(params) if isinstance(p, kind))


def native(params: tuple[Param, ...], result: Result, c: str, includes: tuple[str, ...] = ()) -> Native:
    return Native(
        tuple(p.type if isinstance(p, Limited | Passed | Kept) else p for p in params),
        result.type if isinstance(result, Waits) else result,
        c,
        includes,
        tuple(p.limit if isinstance(p, Limited) else None for p in params),
        positions(params, Passed),
        positions(params, Kept),
        isinstance(result, Waits),
    )


def native_table(signatures: Signatures, includes: tuple[str, ...] = ()) -> Natives:
    return {name: (native(params, result, f"tt_{name}", includes),) for name, (params, result) in signatures.items()}


def lookup(natives: Natives, name: str, types: Sequence[Type]) -> Native | None:
    return next((native for native in natives.get(name, ()) if native.params == tuple(types)), None)


def built(source: str, at: ast.AST) -> list[ast.stmt]:
    tree = parsed(source)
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
