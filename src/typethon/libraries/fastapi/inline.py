import ast
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.names import V
from typethon.libraries.fastapi.params import Function, signature
from typethon.middle.natives import built
from typethon.syntax.astutil import placed
from typethon.syntax.contracts import INOUT, contract_of
from typethon.syntax.flow import first_return
from typethon.syntax.made_names import made_name
from typethon.syntax.names import rebound_name
from typethon.syntax.scopes import ScopeMap, bound_names, global_names, rename_keywords, second_copy
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import copied, own_nodes, walk

THROUGH = ast.Try | ast.With | ast.AsyncWith
SHARED = tuple(f"{V}{name}" for name in ("request", "sub", "tasks", "ws"))


@dataclass(frozen=True)
class Expansion:
    scope: str
    values: dict[str, str]
    var: str
    returns: str
    mark: str = ""


def typed(returns: str) -> str:
    return f": {returns}" if returns else ""


def yield_of(node: Function) -> ast.expr | None:
    points = [n for n in own_nodes(node) if isinstance(n, ast.Yield)]
    returns = first_return(node)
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


def lent_names(node: Function, values: dict[str, str]) -> dict[str, str]:
    changed = {n.id for n in own_nodes(node) if rebound_name(n)}
    found: dict[str, str] = {}
    for arg, _ in signature(node):
        value = values.get(arg.arg, "")
        lent = value in SHARED or (arg.annotation is not None and contract_of(arg.annotation)[0] == INOUT)
        if lent and value.isidentifier() and arg.arg not in changed:
            found[arg.arg] = value
    return found


def names_given(node: Function, scope: str, values: dict[str, str]) -> dict[str, str]:
    return {name: f"{scope}_{name}" for name in bound_names(node) - global_names(walk(node))} | lent_names(node, values)


def yielded_name(node: Function, scope: str, values: dict[str, str]) -> str | None:
    value = yield_of(node)
    return names_given(node, scope, values).get(value.id) if isinstance(value, ast.Name) else None


class Expanded(ScopeMap):
    def __init__(self, names: dict[str, str], ex: Expansion, rest: Callable[[], list[ast.stmt]]) -> None:
        super().__init__(names)
        self.ex = ex
        self.rest = rest

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        if not isinstance(node.value, ast.Yield):
            return node
        value = node.value.value
        kept: list[ast.stmt] = []
        if value is not None and not (isinstance(value, ast.Name) and value.id.startswith("$")):
            [stmt] = built(f"{self.ex.var}{typed(self.ex.returns)} = 0", node) if self.ex.returns != "None" else [node]
            if isinstance(stmt, ast.AnnAssign | ast.Assign):
                stmt.value = value
                kept = [stmt]
        return [*kept, *self.rest()]


def expanded(node: Function, ex: Expansion, rest: Callable[[], list[ast.stmt]]) -> list[ast.stmt]:
    lent = lent_names(node, ex.values)
    names = {name: made_name(given) for name, given in names_given(node, ex.scope, ex.values).items()}
    bind: list[ast.stmt] = []
    for arg in [a for a, _ in signature(node) if a.arg not in lent]:
        [stmt] = built(f"{ex.scope}_{arg.arg}: int = {ex.values[arg.arg]}", arg)
        assert isinstance(stmt, ast.AnnAssign) and arg.annotation is not None
        stmt.annotation = copied(contract_of(arg.annotation)[1])
        bind.append(placed(stmt, arg))
    body = second_copy(node.body, f"${ex.mark or ex.scope}")
    rename_keywords(body, names)
    return [*bind, *replaced_in(body, Expanded(names, ex, rest))]
