import ast
import platform
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from typethon.middle.library import QUALIFIER, Library
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.made_names import renamed
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import walk

SHARED = "typethon.libraries."
HOST_VALUES: Mapping[str, int | str] = {"PYTHON": PYTHON, "PYTHON_VERSION": platform.python_version()}


@dataclass(frozen=True)
class Source:
    imports: tuple[ast.stmt, ...]
    defs: dict[str, ast.stmt]
    exports: tuple[str, ...]


def defined_name(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, ast.FunctionDef | ast.ClassDef):
        return stmt.name
    return assigned_name(stmt)


def is_future(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"


def versioned(stmt: ast.stmt, host: Mapping[str, int | str]) -> None:
    if isinstance(stmt, ast.ClassDef):
        for part in stmt.body:
            name = f"{stmt.name}.{assigned_name(part)}"
            if name in host and isinstance(part, ast.Assign):
                part.value = placed(ast.Constant(host[name]), part)
        return
    name = defined_name(stmt)
    if name is not None and name in host and isinstance(stmt, ast.AnnAssign):
        stmt.value = placed(ast.Constant(host[name]), stmt)


def runs(test: ast.expr) -> bool:
    if not isinstance(test, ast.Compare) or not tree_text(test).startswith("sys.version_info >= ("):
        raise ValueError(f"a library branches on `sys.version_info >= (3, N)` only, not on `{tree_text(test)}`")
    return sys.version_info >= ast.literal_eval(test.comparators[0])


def host_values(library: Library) -> Mapping[str, int | str]:
    return {**HOST_VALUES, **library.host}


def read(library: Library, module: str) -> Source:
    return read_file(library.sources[module], tuple(host_values(library).items()))


def statements(path: str) -> list[ast.stmt]:
    tree = ast.parse(files("typethon").joinpath("libraries", path).read_text())
    for node in walk(tree):
        renamed(node)
    return joined(tree.body)


def joined(body: list[ast.stmt]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        module = stmt.module if isinstance(stmt, ast.ImportFrom) else None
        if module is not None and module.startswith(SHARED):
            out += statements(f"{module.removeprefix(SHARED).replace('.', '/')}.py")
        elif isinstance(stmt, ast.If):
            out += joined(stmt.body if runs(stmt.test) else stmt.orelse)
        else:
            out.append(stmt)
    return out


@cache
def read_file(path: str, host: tuple[tuple[str, int | str], ...]) -> Source:
    imports: list[ast.stmt] = []
    defs: dict[str, ast.stmt] = {}
    exports: tuple[str, ...] = ()
    for stmt in statements(path):
        name = defined_name(stmt)
        versioned(stmt, dict(host))
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            imports += [] if is_future(stmt) else [stmt]
        elif isinstance(stmt, ast.Assign) and name == "__all__":
            exports = tuple(ast.literal_eval(stmt.value))
        elif name is not None:
            defs[name] = stmt
    return Source(tuple(imports), defs, exports)


def provided(library: Library, module: str) -> tuple[str, ...]:
    exports = [n for n in read(library, module).exports if QUALIFIER not in n and n not in library.imported_from]
    named = [n for n in exports if library.since.get(n, (0, 0)) <= sys.version_info]
    return tuple(dict.fromkeys((*named, *library.only_as)))
