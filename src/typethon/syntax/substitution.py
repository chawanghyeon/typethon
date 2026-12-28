import ast
from collections.abc import Callable, Mapping

from typethon.syntax.astutil import placed
from typethon.syntax.scopes import (
    Bound,
    Comprehension,
    ComprehensionScopes,
    Function,
    ScopeMap,
    comprehension_targets,
    names_module,
    parameter_names,
    rename_keywords,
    scope_table,
    visit_item,
)
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import copied

HIDING = (Bound.STORED, Bound.LEAKED, Bound.CAUGHT, Bound.CAPTURED, Bound.DEFINED)


def scope_names(node: Function) -> set[str]:
    scope = scope_table(node)
    return (scope.names(*HIDING) | parameter_names(node.args)) - set(scope.outer)


class Replaced(ComprehensionScopes):
    def __init__(self, values: Mapping[str, ast.expr]) -> None:
        self.values = values
        self.hidden: list[set[str]] = []

    def enter(self, node: Comprehension) -> None:
        self.hidden.append(comprehension_targets(node))

    def leave(self) -> None:
        self.hidden.pop()

    def hides(self, name: str) -> bool:
        return any(name in names for names in self.hidden)

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        names = scope_names(node)
        node.args = self.visit(node.args)
        self.hidden.append(names)
        node.body = self.visit(node.body)
        self.leave()
        return node

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        names = scope_names(node)
        node.args = self.visit(node.args)
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.returns = self.visit(node.returns) if node.returns else None
        self.hidden.append(names)
        node.body = replaced_in(node.body, self)
        self.leave()
        return node

    visit_FunctionDef = function
    visit_AsyncFunctionDef = function

    def visit_Name(self, node: ast.Name) -> ast.expr:
        read = isinstance(node.ctx, ast.Load)
        value = None if self.hides(node.id) or names_module(node) else self.values.get(node.id)
        if isinstance(value, ast.Name):
            return placed(ast.Name(value.id, node.ctx), node)
        return placed(copied(value), node) if read and value is not None else node


def renamed(old: str, new: str) -> Replaced:
    return Replaced({old: ast.Name(new, ast.Load())})


def renamed_within(body: list[ast.stmt], names: Mapping[str, str]) -> list[ast.stmt]:
    rename_keywords(body, names)
    return replaced_in(body, ScopeMap(names))


def own_targets(e: Comprehension, fresh: Callable[[], str]) -> None:
    written = sorted(name for name in comprehension_targets(e) if "$" not in name[1:])
    other = Replaced({name: ast.Name(f"$v{fresh()}", ast.Load()) for name in written})
    source, e.generators[0].iter = e.generators[0].iter, ast.Constant(None)
    e.generators = [other.visit(generator) for generator in e.generators]
    e.generators[0].iter = source
    visit_item(e, other)
