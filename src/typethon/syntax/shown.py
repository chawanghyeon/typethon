import ast

from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.rebinding import Position, function_path, path_to, start
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import children, walk

SHOWING = ("print", "str", "repr")
LOOPS = (ast.For, ast.AsyncFor, ast.While)
PARTS = (ast.BinOp, ast.UnaryOp, ast.Tuple, ast.List, ast.Dict)


def values_shown(e: ast.AST) -> list[ast.expr]:
    if isinstance(e, ast.FormattedValue):
        return [e.value] if e.format_spec is None else []
    if isinstance(e, ast.Compare):
        return [e.left] if isinstance(e.ops[0], ast.Is | ast.IsNot) else []
    return e.args if isinstance(e, ast.Call) and called_name(e) in SHOWING else []


def parts_shown(e: ast.AST) -> list[ast.AST]:
    held = [e.body, e.orelse] if isinstance(e, ast.IfExp) else children(e) if isinstance(e, PARTS) else []
    return [e, *(part for inner in held for part in parts_shown(inner))]


def printed_in(scope: ast.AST) -> list[ast.AST]:
    shown = [e for n in walk(scope) if not isinstance(n, ast.Compare) for e in values_shown(n)]
    return [part for e in shown for part in parts_shown(e)]


def prints_variable(scope: ast.AST, name: str) -> bool:
    return any(isinstance(part, ast.Name) and part.id == name for part in printed_in(scope))


def function_at(tree: ast.Module, place: Position) -> ast.AST:
    path = function_path(tree, place)
    return path[0].parent if path else tree


def prints_result(tree: ast.Module, place: Position, text: str) -> bool:
    scope = function_at(tree, place)
    if any(isinstance(part, ast.Call) and start(part) == place for part in printed_in(scope)):
        return True
    given = [s for s in walk(scope) if isinstance(s, ast.Assign | ast.AnnAssign) and s.value is not None]
    names = [assigned_name(s) for s in given if s.value and start(s.value) == place and tree_text(s.value) == text]
    return any(name is not None and prints_variable(scope, name) for name in names)


def may_stay_whole(tree: ast.Module, target: ast.Name) -> bool:
    path = function_path(tree, start(target))
    around = [step.parent for step in path_to(tree, start(target))]
    inside = around[around.index(path[0].parent) :] if path else around
    chosen = any(isinstance(n, ast.If) for n in inside) and not any(isinstance(n, LOOPS) for n in inside)
    return chosen and prints_variable(function_at(tree, start(target)), target.id)
