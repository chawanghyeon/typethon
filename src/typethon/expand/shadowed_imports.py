import ast
from collections.abc import Container

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Libraries
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import Imported, imports_in
from typethon.syntax.names import plain_names, untaken
from typethon.syntax.scopes import (
    Comprehension,
    ComprehensionScopes,
    Function,
    comprehension_targets,
    names_module,
    scope_table,
)
from typethon.syntax.walk import walk
from typethon.validate.imports import provided_modules


def bound_inside(tree: ast.Module) -> set[str]:
    found = set[str]()
    for node in walk(tree):
        if isinstance(node, Function | ast.ClassDef):
            found |= set(scope_table(node).sites)
        elif isinstance(node, Comprehension):
            found |= comprehension_targets(node)
    return found


class ImportNames(ComprehensionScopes):
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names
        self.hidden: list[set[str]] = []

    def enter(self, node: Comprehension) -> None:
        self.hidden.append(comprehension_targets(node))

    def leave(self) -> None:
        self.hidden.pop()

    def visit_Name(self, node: ast.Name) -> ast.Name:
        hidden = names_module(node) or any(node.id in names for names in self.hidden)
        if isinstance(node.ctx, ast.Load) and not hidden:
            node.id = self.names.get(node.id, node.id)
        return node

    def within(self, body: list[ast.stmt], names: set[str]) -> list[ast.stmt]:
        self.hidden.append(names)
        made = [self.visit(s) for s in body]
        self.hidden.pop()
        return made

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.stmt:
        names, body, node.body = set(scope_table(node).sites), node.body, []
        self.generic_visit(node)
        node.body = self.within(body, names)
        return node

    visit_FunctionDef = function
    visit_AsyncFunctionDef = function

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        node.args = self.visit(node.args)
        self.hidden.append(set(scope_table(node).sites))
        node.body = self.visit(node.body)
        self.hidden.pop()
        return node


def may_move(i: Imported, sources: Container[str]) -> bool:
    return "." not in i.path if i.whole else i.absolute and i.module in sources


def spelled_as_modules(tree: ast.Module, libraries: Libraries) -> set[str]:
    renamed = {i.path for i in imports_in(tree) if i.renamed and i.path != i.module.partition(".")[0]}
    modules = {module.partition(".")[0] for module in provided_modules(libraries)} if renamed else set()
    return renamed & modules - defined_names(tree)


def name_imports_apart(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    move_imports(tree, bound_inside(tree) | spelled_as_modules(tree, libraries), errors, libraries)


def move_imports(tree: ast.Module, clashing: set[str], errors: Diagnostics, libraries: Libraries) -> None:
    found = [i for i in imports_in(tree) if i.path in clashing and may_move(i, libraries.sources)]
    taken = clashing | set(plain_names(walk(tree)))
    names = {i.path: untaken(f"{i.path}_module", taken) for i in found}
    if not names:
        return
    ImportNames(names).visit(tree)
    for i in found:
        i.alias.asname = names[i.path]
    errors.renames.update({made: name for name, made in names.items()})
