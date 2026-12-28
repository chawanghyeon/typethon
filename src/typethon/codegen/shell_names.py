import ast
import builtins
from collections.abc import Collection, Iterable, Mapping
from functools import cache
from importlib.util import resolve_name
from textwrap import indent
from typing import TypeVar

from typethon.codegen.shelves import Shelf
from typethon.diagnostics.private_names import written_tree
from typethon.middle.function_names import starts
from typethon.middle.program import Program
from typethon.middle.types import Kind, OpaqueT
from typethon.syntax.annotation_parts import metadata_in
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import defines, definition_names
from typethon.syntax.expressions import changes_part, dotted_name
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.names import loaded_names
from typethon.syntax.scopes import bound_names, global_names
from typethon.syntax.statements import assigned_call
from typethon.syntax.walk import Transformer, copied, walk

MAKERS = {"NewType", "ParamSpec", "TypeVar", "float", "frozenset", "hasattr", "sorted", "tuple"}
DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
QUIET = (ast.AnnAssign, ast.Assign, ast.If, ast.Import, ast.ImportFrom, ast.Pass, ast.Try)
S = TypeVar("S", ast.Import, ast.ImportFrom)


@cache
def parsed(text: str) -> ast.Module:
    return written_tree(text)


def kept_objects(prog: Program) -> dict[str, str]:
    begun = [func for name, func in prog.funcs.items() if starts(name)]
    held = {name: var.type for func in begun for name, var in func.vars.items() if var.kind is Kind.GLOBAL}
    return {name: name for name, t in held.items() if isinstance(t, OpaqueT) and t.rules.open}


def names_read(e: ast.AST) -> set[str]:
    return loaded_names(e) - bound_names(e)


def names_quoted(text: str) -> set[str]:
    try:
        return names_read(ast.parse(text, mode="eval"))
    except (SyntaxError, ValueError):
        return set()


def is_guard(s: ast.stmt) -> bool:
    return isinstance(s, ast.If) and "__name__" in loaded_names(s.test)


def names_made(s: ast.stmt) -> set[str]:
    if defines(s):
        return {s.name}
    nodes = list(walk(s))
    return bound_names(s) | definition_names(nodes) | {i.local for n in nodes for i in imported_by(n)}


def holds_display(s: ast.stmt) -> bool:
    values = [n.value for n in walk(s) if isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None]
    made = [value for value in values if not isinstance(value, ast.Subscript | ast.BinOp)]
    return any(isinstance(n, DISPLAYS) for value in made for n in walk(value))


class OneImport(Transformer):
    def __init__(self, name: str) -> None:
        self.name = name

    def kept(self, node: S) -> S | ast.Pass:
        node.names = [i.alias for i in imported_by(node) if i.local == self.name]
        return node if node.names else ast.Pass()

    def visit_Import(self, node: ast.Import) -> ast.stmt:
        return self.kept(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.stmt:
        return self.kept(node)


class Room:
    def __init__(self, shelf: Shelf, held: Mapping[str, str], module: str, pure: Collection[str]) -> None:
        self.prog, self.shelf, self.module, self.pure = shelf.prog, shelf, module, {*MAKERS, *pure}
        self.held = {name: place for name, place in held.items() if name in shelf.prog.written}
        self.kept = kept_objects(shelf.prog)
        self.objects: dict[str, str] = {}
        self.lines: list[str] = []
        self.loaded: dict[str, str] = {}
        self.late: dict[str, str] = {}
        self.done: dict[str, tuple[tuple[str, ...], bool]] = {}
        self.files: set[str] = set()
        self.lost = ""

    def lacks(self, names: Collection[str], quoted: Collection[str]) -> str:
        self.lost = ""
        missing = [name for name in sorted(names) if not self.give(name, self.module)]
        lost = self.lost or "".join(missing[:1])
        for name in sorted(quoted):
            self.give(name, self.module)
        return lost

    def waits(self, names: Collection[str]) -> list[str]:
        return sorted(name for name in names if name in self.loaded or name in self.late)

    def keep(self, name: str, lines: list[str], needed: Collection[str]) -> None:
        if awaited := self.waits(needed):
            ready = " and ".join(f"{n!r} in globals()" for n in awaited)
            self.late[name] = f"if {name!r} not in globals() and {ready}:\n{indent(chr(10).join(lines), '    ')}"
        else:
            self.lines += [line for line in lines if line not in self.lines]

    def give(self, name: str, module: str) -> bool:
        origin = self.origin(name, module)
        meant = self.meant(*origin)
        if name not in self.done:
            self.done[name] = (meant, True)
            given = self.put(name, *origin)
            self.done[name] = (meant, given)
            self.lost = self.lost or ("" if given else name)
        return self.done[name] == (meant, True)

    def meant(self, name: str, module: str) -> tuple[str, ...]:
        found = self.makers(name, module)
        if not found or not all(isinstance(s, ast.Import | ast.ImportFrom) for s in found):
            return (name, module)
        return tuple(tree_text(OneImport(name).visit(copied(s))) for s in found)

    def origin(self, name: str, module: str) -> tuple[str, str]:
        found = [i for s in self.makers(name, module) for n in walk(s) for i in imported_by(n) if i.local == name]
        read = [place for i in found for place in self.read_from(i, module)]
        return self.origin(*read[0]) if read else (name, module)

    def makers(self, name: str, module: str) -> list[ast.stmt]:
        return [s for s in self.tree(module).body if name and not is_guard(s) and name in names_made(s)]

    def tree(self, module: str) -> ast.Module:
        return parsed(next((top.text for top in self.prog.files.values() if top.module == module), ""))

    def postponed(self, notes: Iterable[ast.expr] = ()) -> bool:
        made = {*self.files, *self.objects}
        paths = [dotted_name(n) or "" for e in notes for n in walk(e) if isinstance(n, ast.Attribute)]
        found = imports_in(self.tree(self.module))
        written = any(i.module == "__future__" and i.name == "annotations" for i in found)
        return written or (self.prog.postponed and not made.isdisjoint(path.partition(".")[0] for path in paths))

    def read_from(self, i: Imported, module: str) -> list[tuple[str, str]]:
        files = self.prog.bundle.files
        inside = module in files and files[module].label.endswith("__init__.py")
        package = module if inside else module.rpartition(".")[0]
        owner = resolve_name("." * i.level + i.module, package) if i.level and files else i.module
        whole = f"{owner}.{i.name}" if not i.whole else owner if i.aliased or i.local not in files else i.local
        if whole in files:
            return [("", whole)]
        return [(i.name, owner)] if owner in files else []

    def put(self, name: str, member: str, module: str) -> bool:
        if not member:
            return self.put_file(name, module)
        if member != name:
            given = self.give(member, module)
            if given:
                self.keep(name, [f"{name} = {member}"], [member])
            return given
        if self.put_object(name, module):
            return True
        found = self.makers(name, module)
        return self.run(name, module, found) if found else hasattr(builtins, name)

    def put_object(self, name: str, module: str) -> bool:
        for places, given in ((self.held, self.objects), (self.kept, self.loaded)):
            own = next((n for n in places if self.written_in(n, name, module)), None)
            if own is not None:
                given[name] = places[own]
                return True
        return False

    def written_in(self, own: str, name: str, module: str) -> bool:
        return self.prog.renames.get(own, own) == name and self.prog.bundle.homes.get(own, module) == module

    def put_file(self, name: str, module: str) -> bool:
        self.files.add(name)
        if self.prog.bundle.files[module].listed:
            self.objects[name] = self.shelf.module(module)
        return True

    def run(self, name: str, module: str, found: list[ast.stmt]) -> bool:
        shared = any(map(holds_display, found)) and self.changed(name, module)
        if shared or not all(self.is_quiet(s, module) for s in found):
            return False
        kept = [OneImport(name).visit(copied(s)) for s in found]
        needed = set[str]().union(*map(names_read, kept))
        if not all([self.give(n, module) for n in sorted(needed)]) or needed & self.files:
            return False
        self.keep(name, list(map(tree_text, kept)), needed)
        return True

    def is_quiet(self, s: ast.stmt, module: str) -> bool:
        nodes = list(walk(s))
        noted = {n for part in metadata_in(s) for n in walk(part)}
        calls = [n for n in nodes if isinstance(n, ast.Call) and n not in noted]
        plain = all(isinstance(n, QUIET) for n in nodes if isinstance(n, ast.stmt))
        return plain and all(self.is_pure(dotted_name(call.func) or "", module) for call in calls)

    def is_pure(self, path: str, module: str) -> bool:
        made = [called_name(assigned_call(s) or s) for s in self.makers(path, module)]
        return path in self.pure or path.partition(".")[2] in self.pure or "NewType" in made

    def changed(self, name: str, module: str) -> bool:
        tree = self.tree(module)
        loose = [s for s in tree.body if isinstance(s, ast.Expr | ast.For | ast.While | ast.With)]
        parts = [n for s in tree.body if not defines(s) for n in walk(s) if changes_part(n)]
        elsewhere = any(self.written_in(n, name, module) for n in self.prog.bundle.changed)
        return elsewhere or name in global_names(walk(tree)).union(*map(loaded_names, [*loose, *parts]))
