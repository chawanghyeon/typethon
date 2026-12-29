import ast
import sys
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from functools import partial
from itertools import takewhile
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, FileTop, error_in, syntax_span
from typethon.diagnostics.load_order import SCRIPT
from typethon.diagnostics.private_names import written_tree
from typethon.middle.bundle import folders_above
from typethon.middle.library import Libraries
from typethon.resolve.decided import Place, decide, is_type_checking, refuses_to_load
from typethon.resolve.package_reads import Location, key_of, package_of
from typethon.resolve.package_versions import Facts, write_versions
from typethon.resolve.quiet_files import Import, QuietFile, Reach
from typethon.syntax.astutil import keep_written, mark_looped
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.walk import walk
from typethon.validate.entry_guard import is_main_guard
from typethon.validate.syntax import import_line

UNREADABLE = (CompileError, OSError, UnicodeDecodeError)
HOMES = {"typing": "collections.abc"}


def parse(source: str) -> ast.Module:
    try:
        module, written = written_tree(source), written_tree(source)
        mark_looped(written)
        keep_written(module, written)
        return module
    except SyntaxError as e:
        raise error_in(syntax_span(source, e), Code.INVALID_SYNTAX, e.msg) from None


def read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as f:
        return f.read()


def reads_name(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) for n in walk(node))


def opening(tree: ast.Module) -> list[ast.stmt]:
    return list(takewhile(lambda s: not reads_name(s), tree.body))


def at_home(path: str) -> str:
    module, dot, name = path.rpartition(".")
    return f"{HOMES.get(module, module)}{dot}{name}"


def file_top(tree: ast.Module, text: str, path: str = "", module: str = SCRIPT) -> FileTop:
    first = opening(tree)
    given = [i for s in first for i in imported_by(s)]
    last = {i.local: at_home(i.bound) for i in given}
    found = [i for i in given if i.absolute and last[i.local] == at_home(i.bound)]
    checked = [s for s in tree.body if isinstance(s, ast.If) and is_type_checking(s.test)]
    typed = [i for s in checked for inner in s.body for i in imported_by(inner) if i.absolute]
    names = tuple((i.module, i.name, i.local) for i in [*typed, *found] if not i.whole)
    modules = tuple((i.module, i.alias.asname or i.module) for i in found if i.whole)
    lists = tuple(
        (s.module, end.end_lineno or end.lineno, end.end_col_offset or 0)
        for s in first
        if isinstance(s, ast.ImportFrom) and s.module and not s.level and (end := s.names[-1]).name != "*"
    )
    own = frozenset(functions_by_name(tree.body))
    classes = frozenset(s.name for s in tree.body if isinstance(s, ast.ClassDef))
    package = module if path.endswith("__init__.py") else module.rpartition(".")[0]
    paths = [absolute_path(package, i.bound) for s in tree.body for i in imported_by(s)]
    loads = frozenset(p for path in paths for p in (path, path.rpartition(".")[0]) if p)
    return FileTop(import_line(tree), names, modules, text, lists, path, module, own, classes, loads)


def absolute_path(package: str, path: str) -> str:
    rest = path.lstrip(".")
    level = len(path) - len(rest)
    parts = package.split(".") if package and level else []
    return ".".join([*parts[: len(parts) - level + 1], rest])


def paths_stated(tree: ast.Module, package: str, key: str) -> set[str]:
    given = {i.local: absolute_path(package, i.bound) for n in walk(tree) for i in imported_by(n)}
    names = [name for n in walk(tree) if isinstance(n, ast.Global) for name in n.names]
    return {given.get(name, f"{key}.{name}") for name in names}


def always_loads(i: Imported) -> None:
    return None


@dataclass(frozen=True)
class Files:
    locate: Callable[[str], Location | None]
    finds: Callable[[str, Imported], bool]
    label_of: Callable[[Location], str]

    def path(self, key: str) -> Path | None:
        location = self.locate(key)
        return None if location is None else location.path

    def tree(self, key: str) -> ast.Module | None:
        path = self.path(key)
        with suppress(*UNREADABLE):
            return None if path is None else parse(read(path))
        return None

    def package(self, key: str) -> str:
        location = self.locate(key)
        return key if location is None else package_of(key, location)

    def origin(self, package: str, i: Imported) -> str:
        path, seen = absolute_path(package, i.bound), set[str]()
        while path not in seen and (held := self.passed_on(package, i, path)) is not None:
            seen.add(path)
            package, i = held
            path = absolute_path(package, i.bound)
        return path

    def passed_on(self, package: str, i: Imported, path: str) -> tuple[str, Imported] | None:
        key = key_of(package, i)
        tree = None if i.whole or not key else self.tree(key)
        if tree is None or i.name in defined_names(tree):
            return None
        home = self.package(key)
        given = [j for j in imports_in(tree) if j.local == i.name and absolute_path(home, j.bound) != path]
        return (home, given[-1]) if given else None

    def read_for(self, package: str, i: Imported) -> list[str]:
        key = key_of(package, i)
        member = f"{key}.{i.name}" if key else i.name
        keys = [key, member] if not i.whole and self.locate(member) is not None else [key]
        return [k for full in keys for k in [*folders_above(full), full] if k]


@dataclass
class Loads:
    files: Files
    libraries: Libraries
    run_above: Callable[[str], set[str]]
    joining: bool
    executable: bool
    started: dict[str, int] = field(default_factory=dict)
    before: dict[str, set[str]] = field(default_factory=dict)
    calm: dict[tuple[str, str], bool] = field(default_factory=dict)
    refused: dict[str, str | None] = field(default_factory=dict)
    opened: set[str] = field(default_factory=set)
    stated: set[str] = field(default_factory=set)

    def refusing(self, package: str, i: Imported) -> str | None:
        return next(filter(None, map(self.refused_by, self.files.read_for(package, i))), None)

    def refused_by(self, key: str) -> str | None:
        if key not in self.refused:
            at = self.files.locate(key)
            self.refused[key] = self.files.label_of(at) if at is not None and self.refuses(key) else None
        return self.refused[key]

    def refuses(self, key: str) -> bool:
        path, errors = self.files.path(key), Diagnostics()
        finds = partial(self.files.finds, self.files.package(key))
        with suppress(*UNREADABLE):
            text = "" if path is None else read(path)
            tree = parse(text)
            errors.tops[-1] = file_top(tree, text)
            decide(tree, Place(self.libraries, errors, finds, always_loads))
            return refuses_to_load(tree)
        return False

    def is_function(self, package: str, i: Imported) -> bool:
        tree = None if i.whole else self.files.tree(key_of(package, i))
        return tree is not None and i.name in functions_by_name(tree.body)

    def start(self, tree: ast.Module, package: str) -> None:
        self.stated |= paths_stated(tree, package, "")
        self.start_with(tree, package, self.started)

    def start_with(self, tree: ast.Module, package: str, started: dict[str, int]) -> None:
        found = [i for i in imports_in(tree) if self.files.finds(package, i)]
        for key in [k for i in found for k in self.files.read_for(package, i)]:
            if key in started:
                continue
            started[key] = sys.maxsize
            inner = self.files.tree(key)
            if inner is not None:
                self.stated |= paths_stated(inner, self.files.package(key), key)
                self.start_with(inner, self.files.package(key), started)
            started[key] = len(started)

    def changes(self, package: str, path: str) -> bool:
        full = absolute_path(package, path)
        key = full.rpartition(".")[0]
        if key and key not in self.opened:
            self.opened.add(key)
            tree = self.files.tree(key)
            self.stated |= set() if tree is None else paths_stated(tree, self.files.package(key), key)
        return full in self.stated

    def loaded_before(self, reader: str) -> set[str]:
        if reader not in self.before:
            tree, started = self.files.tree(reader) if self.joining else None, dict[str, int]()
            if tree is None:
                limit = self.started.get(reader, sys.maxsize)
                started = {key: at for key, at in self.started.items() if at < limit}
            else:
                self.start_with(tree, self.files.package(reader), started)
            self.before[reader] = self.run_above(reader) | started.keys()
        return self.before[reader]

    def quiet(self, package: str, reader: str, i: Imported) -> bool:
        loaded = self.loaded_before(reader)
        return all(key in loaded or self.is_calm(key, reader) for key in self.files.read_for(package, i))

    def is_calm(self, key: str, reader: str) -> bool:
        if (key, reader) not in self.calm:
            self.calm[key, reader] = True
            self.calm[key, reader] = self.files.path(key) is None or self.reads_calmly(key, reader)
        return self.calm[key, reader]

    def reads_calmly(self, key: str, reader: str) -> bool:
        tree, package = self.files.tree(key), self.files.package(key)

        def calm(node: Import) -> bool:
            found = [i for i in imported_by(node) if self.files.finds(package, i)]
            return all(self.quiet(package, reader, i) for i in found)

        if tree is None:
            return False
        if self.executable:
            write_versions(tree, Facts(self.libraries.versioned, package), Diagnostics())

        def is_value(i: Imported, called: bool) -> bool:
            return not called and not self.is_function(package, i)

        finds, changes = partial(self.files.finds, package), partial(self.changes, package)
        file = QuietFile(tree, self.libraries, Reach(True, calm, finds, is_value, changes))
        return all(is_main_guard(s) or file.is_quiet(s) for s in tree.body)
