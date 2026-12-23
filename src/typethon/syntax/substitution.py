import ast
from collections.abc import Mapping

from typethon.syntax.astutil import (
    Comprehension,
    ComprehensionScopes,
    comprehension_targets,
    is_store,
    nodes_in,
    own_nodes,
    parameter_names,
    placed,
    replaced_in,
)
from typethon.syntax.walk import copied

Scope = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
NAMING = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler)


def scope_names(node: Scope) -> set[str]:
    parts = own_nodes(node)
    named = {n.name for n in parts if isinstance(n, NAMING) and n.name is not None}
    loops = [g.target for n in parts if isinstance(n, Comprehension) for g in n.generators]
    inner = {id(n) for n in nodes_in(loops)}
    outer = {name for n in parts if isinstance(n, ast.Nonlocal | ast.Global) for name in n.names}
    return (named | parameter_names(node.args) | {n.id for n in parts if is_store(n) and id(n) not in inner}) - outer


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
        node.args = self.visit(node.args)
        self.hidden.append(scope_names(node))
        node.body = self.visit(node.body)
        self.leave()
        return node

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        node.args = self.visit(node.args)
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.returns = self.visit(node.returns) if node.returns else None
        self.hidden.append(scope_names(node))
        node.body = replaced_in(node.body, self)
        self.leave()
        return node

    visit_FunctionDef = function
    visit_AsyncFunctionDef = function

    def visit_Name(self, node: ast.Name) -> ast.expr:
        read = isinstance(node.ctx, ast.Load)
        value = None if self.hides(node.id) else self.values.get(node.id)
        if isinstance(value, ast.Name):
            return placed(ast.Name(value.id, node.ctx), node)
        return placed(copied(value), node) if read and value is not None else node


def renamed(old: str, new: str) -> Replaced:
    return Replaced({old: ast.Name(new, ast.Load())})
