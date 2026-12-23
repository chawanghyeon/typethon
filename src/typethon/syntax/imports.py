import ast
from collections.abc import Callable, Iterable
from dataclasses import dataclass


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
