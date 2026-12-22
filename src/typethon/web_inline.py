import ast
import copy
from collections.abc import Callable
from dataclasses import dataclass

from typethon.astutil import hide_locals, is_store, placed, replaced_in
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.web_names import V
from typethon.web_params import Function, own_nodes, signature

THROUGH = ast.Try | ast.With | ast.AsyncWith


@dataclass(frozen=True)
class Expansion:
    scope: str
    values: dict[str, str]
    var: str
    returns: str


def made_name(name: str) -> str:
    return "$" + name[len(V) :] if name.startswith(V) else name


def renamed(node: ast.AST) -> None:
    for attribute in ("id", "name", "arg"):
        value = getattr(node, attribute, None)
        if isinstance(value, str):
            setattr(node, attribute, made_name(value))


def built(source: str, at: ast.AST) -> list[ast.stmt]:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        renamed(node)
    hide_locals(tree)
    for node in ast.walk(tree):
        placed(node, at)
    return tree.body


def yield_of(node: Function) -> ast.expr | None:
    points = [n for n in own_nodes(node) if isinstance(n, ast.Yield)]
    returns = next((n for n in own_nodes(node) if isinstance(n, ast.Return)), None)
    if len(points) != 1 or returns is not None or not reaches(node.body, points[0]):
        raise error_at(
            returns or node,
            Code.INVALID_GENERATOR,
            f"`{node.name}` is a dependency, which yields exactly once on every path and does not return",
            help_only("write `yield value` once, inside `try` when something runs after it"),
        )
    return points[0].value


def reaches(body: list[ast.stmt], point: ast.Yield) -> bool:
    for stmt in body:
        if isinstance(stmt, ast.Expr) and stmt.value is point:
            return True
        if isinstance(stmt, THROUGH) and reaches(stmt.body, point):
            return True
    return False


def bound_names(node: Function) -> set[str]:
    found = {arg.arg for arg, _ in signature(node)}
    for n in own_nodes(node):
        if is_store(n):
            found.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name is not None:
            found.add(n.name)
    return found


def yielded_name(node: Function, scope: str) -> str | None:
    value = yield_of(node)
    if isinstance(value, ast.Name) and value.id in bound_names(node):
        return f"{scope}_{value.id}"
    return None


class Expanded(ast.NodeTransformer):
    def __init__(self, names: dict[str, str], ex: Expansion, rest: Callable[[], list[ast.stmt]]) -> None:
        self.names = names
        self.ex = ex
        self.rest = rest

    def visit_Name(self, node: ast.Name) -> ast.Name:
        node.id = self.names.get(node.id, node.id)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        if node.name is not None:
            node.name = self.names.get(node.name, node.name)
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        if not isinstance(node.value, ast.Yield):
            return node
        value = node.value.value
        kept: list[ast.stmt] = []
        if value is not None and not (isinstance(value, ast.Name) and value.id.startswith("$")):
            [stmt] = built(f"{self.ex.var}: {self.ex.returns} = 0", node) if self.ex.returns != "None" else [node]
            if isinstance(stmt, ast.AnnAssign):
                stmt.value = value
                kept = [stmt]
        return [*kept, *self.rest()]


def expanded(node: Function, ex: Expansion, rest: Callable[[], list[ast.stmt]]) -> list[ast.stmt]:
    names = {name: made_name(f"{ex.scope}_{name}") for name in bound_names(node)}
    bind: list[ast.stmt] = []
    for arg, _ in signature(node):
        [stmt] = built(f"{ex.scope}_{arg.arg}: int = {ex.values[arg.arg]}", arg)
        assert isinstance(stmt, ast.AnnAssign) and arg.annotation is not None
        stmt.annotation = copy.deepcopy(arg.annotation)
        bind.append(placed(stmt, arg))
    body = copy.deepcopy(node.body)
    return [*bind, *replaced_in(body, Expanded(names, ex, rest))]
