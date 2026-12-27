import ast
from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass
from typing import TypeGuard

GUARD = "guard"
PACKAGE = "package"


@dataclass(frozen=True)
class Imported:
    statement: ast.Import | ast.ImportFrom
    alias: ast.alias

    @property
    def whole(self) -> bool:
        return isinstance(self.statement, ast.Import)

    @property
    def level(self) -> int:
        return 0 if isinstance(self.statement, ast.Import) else self.statement.level

    @property
    def absolute(self) -> bool:
        return self.level == 0

    @property
    def module(self) -> str:
        return self.alias.name if isinstance(self.statement, ast.Import) else self.statement.module or ""

    @property
    def name(self) -> str:
        return self.alias.name

    @property
    def aliased(self) -> bool:
        return self.alias.asname is not None

    @property
    def renamed(self) -> bool:
        return self.path != self.name

    @property
    def path(self) -> str:
        return self.alias.asname or self.alias.name

    @property
    def local(self) -> str:
        return self.path.partition(".")[0]

    @property
    def qualified(self) -> str:
        if self.whole:
            return self.module
        owner = "." * self.level + self.module
        return f"{owner}.{self.name}" if self.module else owner + self.name

    @property
    def bound(self) -> str:
        return self.local if self.whole and not self.aliased else self.qualified


def imported_by(node: ast.AST) -> list[Imported]:
    return [Imported(node, a) for a in node.names] if isinstance(node, ast.Import | ast.ImportFrom) else []


def imports_in(tree: ast.Module) -> list[Imported]:
    return [i for stmt in tree.body for i in imported_by(stmt)]


def table_of(imports: Iterable[Imported]) -> dict[str, Imported]:
    return {i.path: i for i in imports}


def is_emptied(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Import | ast.ImportFrom) and not stmt.names


def taken_imports(tree: ast.Module, wanted: Callable[[Imported], bool]) -> list[Imported]:
    found = [i for i in imports_in(tree) if wanted(i)]
    for i in found:
        i.statement.names = [a for a in i.statement.names if a is not i.alias]
    return found


def drop_imports(tree: ast.Module, wanted: Callable[[Imported], bool]) -> list[Imported]:
    found = taken_imports(tree, wanted)
    tree.body = [stmt for stmt in tree.body if not is_emptied(stmt)]
    return found


def loads_from(stmt: ast.AST, modules: Container[str | None]) -> TypeGuard[ast.ImportFrom]:
    return isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and stmt.module in modules


def keep_names(node: ast.ImportFrom, wanted: Container[str]) -> list[ast.alias]:
    node.names = [a for a in node.names if a.name in wanted]
    return node.names


def drop_empty_imports(tree: ast.Module) -> None:
    tree.body = [n for n in tree.body if not (isinstance(n, ast.ImportFrom) and not n.names)]


def taken_names(tree: ast.Module, modules: Container[str | None], names: Container[str]) -> set[str]:
    found: set[str] = set()
    for node in list(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module in modules:
            found |= {a.name for a in node.names if a.name in names and a.asname is None}
            node.names = [a for a in node.names if a.name not in names or a.asname is not None]
            if not node.names:
                tree.body.remove(node)
    return found


def imports_whole(tree: ast.Module, module: str) -> bool:
    return any_alias(tree, ast.Import, module)


def imports_by_name(tree: ast.Module, name: str) -> bool:
    return any_alias(tree, ast.ImportFrom, name)


def any_alias(tree: ast.Module, kind: type[ast.Import | ast.ImportFrom], name: str) -> bool:
    return any(isinstance(s, kind) and any(a.name == name for a in s.names) for s in tree.body)
