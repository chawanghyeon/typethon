import ast
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from typethon.diagnostics.errors import CompileError
from typethon.syntax.expressions import dotted_name
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.walk import walk
from typethon.validate.exports import bound_by


@dataclass(frozen=True)
class Location:
    path: Path | None
    folder: Path | None


def ancestors(key: str) -> list[str]:
    parts = key.split(".")
    return [".".join(parts[:k]) for k in range(1, len(parts))]


def key_of(package: str, i: Imported) -> str:
    parts = package.split(".") if package and i.level else []
    return ".".join([*parts[: len(parts) - i.level + 1], *filter(None, [i.module])])


def package_of(key: str, location: Location) -> str:
    return key if location.folder is not None else key.rpartition(".")[0]


@dataclass
class PackageReads:
    locate: Callable[[str], Location | None]
    tree_of: Callable[[Path], ast.Module]
    above: set[str]
    opened: set[str] = field(default_factory=set)
    seen: set[str] = field(default_factory=set)

    @property
    def left(self) -> set[str]:
        return self.above - self.opened

    def scan(self, tree: ast.Module, package: str) -> None:
        given: dict[str, str] = {}
        for i in [i for node in walk(tree) for i in imported_by(node)]:
            self.imported(package, i, given)
        for node in walk(tree):
            name = dotted_name(node) if isinstance(node, ast.Attribute) else None
            local, *rest = (name or "").split(".")
            if local in given:
                self.follow(given[local], rest)

    def imported(self, package: str, i: Imported, given: dict[str, str]) -> None:
        key = key_of(package, i)
        member = f"{key}.{i.name}" if key else i.name
        reached = [*ancestors(key), key]
        if i.whole:
            given[i.local] = key if i.aliased else i.local
        else:
            self.read(key, i.name)
            reached.append(member)
            given |= {i.local: member} if self.locate(member) is not None else {}
        for file in filter(None, reached):
            self.visit(file)

    def follow(self, key: str, names: Sequence[str]) -> None:
        for name in names:
            self.read(key, name)
            key = f"{key}.{name}"
            if self.locate(key) is None:
                return

    def read(self, key: str, name: str) -> None:
        if key in self.left and (self.locate(f"{key}.{name}") is None or self.binds(key, name)):
            self.opened.add(key)
            self.visit(key)

    def binds(self, key: str, name: str) -> bool:
        tree = self.file(key)
        apart = [s for s in tree.body if not (isinstance(s, ast.ImportFrom) and self.takes_itself(key, s))]
        return any(name in bound_by(statement) for statement in apart)

    def takes_itself(self, key: str, node: ast.ImportFrom) -> bool:
        return all(key_of(key, i) == key and not i.renamed for i in imported_by(node))

    def file(self, key: str) -> ast.Module:
        location = self.locate(key)
        if location is not None and location.path is not None:
            with suppress(CompileError, OSError, UnicodeDecodeError):
                return self.tree_of(location.path)
        return ast.Module([], [])

    def visit(self, key: str) -> None:
        location = self.locate(key)
        if key in self.seen or key in self.left or location is None:
            return
        self.seen.add(key)
        self.scan(self.file(key), package_of(key, location))
