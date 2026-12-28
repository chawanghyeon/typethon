import ast
from dataclasses import dataclass, field
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Note, error_in, help_only, span_of
from typethon.resolve.decided import Place, is_given
from typethon.resolve.loads import Files, absolute_path, at_home
from typethon.resolve.project_rename import names_of_file, unused
from typethon.syntax.imports import Imported, imports_in, is_emptied
from typethon.syntax.names import names_of, plain_names
from typethon.syntax.scopes import (
    Block,
    Comprehension,
    Function,
    comprehension_targets,
    inner_parts,
    scope_table,
)
from typethon.syntax.walk import walk
from typethon.validate.imports import provided_modules

APART = "import one of the two under another name, with `as`, and use that name where you mean it"


@dataclass
class Kept:
    renames: dict[str, str] = field(default_factory=dict)
    refused: bool = False


def binds(node: ast.AST, name: str) -> TypeGuard[Block]:
    if isinstance(node, Function):
        return name in scope_table(node).sites
    return isinstance(node, Comprehension) and name in comprehension_targets(node)


def reads_of_file(body: list[ast.stmt], name: str) -> list[ast.Name]:
    inner = [part for s in body for n in walk(s) if binds(n, name) for part in inner_parts(n)]
    own = {n for part in inner for n in walk(part)}
    return [n for n in names_of(body, name) if isinstance(n.ctx, ast.Load) and n not in own]


class LastImports:
    def __init__(self, tree: ast.Module, place: Place, package: str, files: Files | None) -> None:
        self.tree = tree
        self.place = place
        self.package = package
        self.files = files
        self.modules = provided_modules(place.libraries)
        self.taken = names_of_file(tree) | set(plain_names(walk(tree)))
        self.kept = Kept()

    def one_thing(self, first: Imported, last: Imported) -> bool:
        paths = {at_home(absolute_path(self.package, i.bound)) for i in (first, last)}
        if len(paths) > 1 and self.files is not None:
            paths = {at_home(self.files.origin(self.package, i)) for i in (first, last)}
        return len(paths) == 1

    def read_before(self, first: Imported, last: Imported) -> ast.Name | None:
        body = self.tree.body
        end = body.index(last.statement)
        between = body[body.index(first.statement) : end]
        if all(isinstance(s, ast.Import | ast.ImportFrom) for s in between):
            return None
        return next(iter(reads_of_file(body[:end], last.local)), None)

    def conflict(self, first: Imported, last: Imported, read: ast.Name) -> CompileError:
        message = f"`{last.local}` is the name of `{first.qualified}` above and of `{last.qualified}` from here on"
        notes = (Note(span_of(read), "this reads the first one"),)
        return error_in(span_of(last.statement), Code.NAME_CONFLICT, message, notes, help_only(APART))

    def give_way(self, earlier: list[Imported], last: Imported) -> None:
        read = self.read_before(earlier[0], last)
        if read is not None:
            self.kept.refused = True
            self.place.errors.record(self.conflict(earlier[0], last, read))
        for i in earlier:
            if is_given(i, self.modules) and not self.place.in_project(i):
                i.statement.names.remove(i.alias)
            else:
                made = unused(f"_{last.local}", self.taken)
                i.alias.asname = made
                self.kept.renames[made] = last.local

    def run(self) -> Kept:
        held: dict[str, list[Imported]] = {}
        for i in imports_in(self.tree):
            if i.name == "*" or i.module == "__future__":
                continue
            earlier = held.setdefault(i.local, [])
            if earlier and not self.one_thing(earlier[0], i):
                self.give_way(earlier, i)
                earlier.clear()
            earlier.append(i)
        self.tree.body = [s for s in self.tree.body if not is_emptied(s)]
        return self.kept


def keep_last_imports(tree: ast.Module, place: Place, package: str, files: Files | None) -> Kept:
    return LastImports(tree, place, package, files).run()
