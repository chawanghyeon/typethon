import ast
import sys
from collections.abc import Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from functools import cache, cached_property
from importlib.util import find_spec, resolve_name
from pathlib import Path

from typethon.resolve.decided import CHECKING, COMPARED
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.expressions import dotted_name
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.statements import assigned_name

FACTS = {"sys.version_info": tuple(sys.version_info), "sys.platform": sys.platform}
TYPED = "py.typed"


def branch(test: ast.expr) -> bool | None:
    if last_name(test) == CHECKING:
        return True
    if not isinstance(test, ast.Compare) or len(test.ops) > 1:
        return None
    fact, compared = FACTS.get(dotted_name(test.left) or ""), COMPARED.get(type(test.ops[0]))
    with suppress(ValueError, TypeError):
        return None if fact is None or compared is None else compared(fact, ast.literal_eval(test.comparators[0]))
    return None


def reached(body: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
    for stmt in body:
        if isinstance(stmt, ast.If):
            runs = branch(stmt.test)
            yield from reached([*(stmt.body if runs is not False else []), *(stmt.orelse if not runs else [])])
        elif isinstance(stmt, ast.Try):
            yield from reached([*stmt.body, *(s for h in stmt.handlers for s in h.body), *stmt.orelse])
        else:
            yield stmt


def by_name(body: Iterable[ast.stmt]) -> dict[str, list[ast.stmt]]:
    found: dict[str, list[ast.stmt]] = {}
    for stmt in reached(body):
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names = [stmt.name]
        else:
            names = [i.local for i in imported_by(stmt)] or [name for name in [assigned_name(stmt)] if name]
        for name in names:
            found.setdefault(name, []).append(stmt)
    return found


@dataclass(frozen=True, eq=False)
class Source:
    name: str
    tree: ast.Module
    whole: bool

    @cached_property
    def names(self) -> dict[str, list[ast.stmt]]:
        return by_name(self.tree.body)

    def module_of(self, i: Imported) -> str:
        if i.absolute:
            return i.module
        with suppress(ImportError):
            return resolve_name("." * i.level + i.module, self.name if self.whole else self.name.rpartition(".")[0])
        return ""


def homes(top: str) -> list[Path]:
    stubs = [folder for p in sys.path if (folder := Path(p, f"{top}-stubs")).is_dir()]
    found = None
    with suppress(ImportError, ValueError):
        found = find_spec(top)
    if found is None:
        return stubs
    folders = found.submodule_search_locations
    return [*stubs, *map(Path, folders if folders is not None else [Path(found.origin or "").with_suffix("")])]


def files(top: str, inner: list[str]) -> Iterator[Path]:
    for home in homes(top):
        path = home.joinpath(*inner)
        for suffix in (".pyi", ".py") if (home / TYPED).exists() else (".pyi",):
            yield path / f"__init__{suffix}"
            yield path.with_name(path.name + suffix)


@cache
def source_of(module: str) -> Source | None:
    top, *inner = module.split(".")
    if top in sys.stdlib_module_names:
        return None
    for file in files(top, inner):
        with suppress(OSError, SyntaxError, ValueError):
            return Source(module, ast.parse(file.read_bytes()), file.stem == "__init__")
    return None
