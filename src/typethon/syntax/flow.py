import ast
from collections.abc import Container

from typethon.syntax.expressions import true_constant
from typethon.syntax.walk import own_nodes, walk


def has_yield(nodes: list[ast.AST]) -> bool:
    return any(isinstance(n, ast.Yield | ast.YieldFrom) for n in nodes)


def suspended_tries(node: ast.AST) -> list[ast.Try]:
    tries = [n for n in walk(node) if isinstance(n, ast.Try) and n.handlers]
    return [t for t in tries if any(isinstance(y, ast.Yield) for s in t.body for y in walk(s))]


def cleans_up(node: ast.AST) -> bool:
    return bool(suspended_tries(node))


def falls_through(body: list[ast.stmt]) -> bool:
    return not body or not isinstance(body[-1], ast.Return | ast.Raise)


def endless(stmt: ast.While) -> bool:
    return true_constant(stmt.test)


def never_empty(e: ast.expr) -> bool:
    if isinstance(e, ast.Tuple | ast.List | ast.Set):
        return not all(isinstance(item, ast.Starred) for item in e.elts)
    if isinstance(e, ast.Constant):
        return bool(e.value)
    if not isinstance(e, ast.Call) or not isinstance(e.func, ast.Name) or e.func.id != "range":
        return False
    bounds = [a.value for a in e.args if isinstance(a, ast.Constant) and isinstance(a.value, int)]
    return len(bounds) == len(e.args) and bounds[2:] != [0] and len(range(*bounds)) > 0


def stops_while(stmt: ast.While) -> bool:
    return endless(stmt) and not any(isinstance(n, ast.Break) for n in walk(stmt))


def stops_try(stmt: ast.Try | ast.TryStar, never: Container[ast.expr]) -> bool:
    if stmt.finalbody and not may_fall_off(stmt.finalbody, never):
        return True
    through = may_fall_off([*stmt.body, *stmt.orelse], never)
    return not through and not any(may_fall_off(h.body, never) for h in stmt.handlers)


def stops_here(stmt: ast.stmt, never: Container[ast.expr]) -> bool:
    if isinstance(stmt, ast.Return | ast.Raise):
        return True
    if isinstance(stmt, ast.If):
        return not may_fall_off(stmt.body, never) and not may_fall_off(stmt.orelse, never)
    if isinstance(stmt, ast.With | ast.AsyncWith):
        return not may_fall_off(stmt.body, never)
    if isinstance(stmt, ast.While):
        return stops_while(stmt)
    if isinstance(stmt, ast.Expr):
        return stmt.value in never
    return isinstance(stmt, ast.Try | ast.TryStar) and stops_try(stmt, never)


def may_fall_off(body: list[ast.stmt], never: Container[ast.expr] = ()) -> bool:
    return not any(stops_here(stmt, never) for stmt in body)


def first_return(func: ast.AST) -> ast.Return | None:
    return next((n for n in own_nodes(func) if isinstance(n, ast.Return)), None)
