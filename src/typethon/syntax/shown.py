import ast
import re
from collections.abc import Callable
from string import Formatter

from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import string_literal
from typethon.syntax.rebinding import Position, function_path, path_to, start
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import children, walk

SHOWING = ("print", "str", "repr")
LOOPS = (ast.For, ast.AsyncFor, ast.While)
LOGGED = ("debug", "info", "warning", "error", "critical", "exception")
FIELD = re.compile(r"%(?:\((\w+)\))?([-#0 +]*(?:\*|\d+)?(?:\.(?:\*|\d+)?)?)([a-zA-Z%])")
SHELVES = (ast.List, ast.Dict, ast.Set, ast.Tuple)
PARTS = (ast.BinOp, ast.UnaryOp, ast.Tuple, ast.List, ast.Dict)


def as_they_are(given: list[ast.expr], template: str) -> list[ast.expr]:
    fields = [(options, kind) for _, options, kind in FIELD.findall(template) if kind != "%"]
    if len(fields) != len(given) or any("*" in options for options, _ in fields):
        return []
    return [value for value, (_, kind) in zip(given, fields, strict=True) if kind in "sr"]


def percent_shown(template: str, right: ast.expr) -> list[ast.expr]:
    if not isinstance(right, ast.Dict):
        return as_they_are(right.elts if isinstance(right, ast.Tuple) else [right], template)
    plain = {name for name, _, kind in FIELD.findall(template) if kind in "sr"}
    return [
        v for k, v in zip(right.keys, right.values, strict=True) if isinstance(k, ast.Constant) and k.value in plain
    ]


def fields_shown(template: str, call: ast.Call) -> list[ast.expr]:
    try:
        fields = [(name, spec) for _, name, spec, _ in Formatter().parse(template) if name is not None]
    except ValueError:
        return []
    plain = [name or str(i) for i, (name, spec) in enumerate(fields) if not spec]
    named = [kw.value for kw in call.keywords if kw.arg in plain]
    return [a for i, a in enumerate(call.args) if str(i) in plain] + named


def template_shown(e: ast.AST) -> list[ast.expr]:
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Mod):
        text = string_literal(e.left)
        return percent_shown(text, e.right) if text is not None else []
    if not isinstance(e, ast.Call) or not isinstance(e.func, ast.Attribute):
        return []
    held = string_literal(e.func.value)
    if held is not None:
        return fields_shown(held, e) if e.func.attr == "format" else []
    logged = string_literal(e.args[0]) if e.func.attr in LOGGED and e.args else None
    return as_they_are(e.args[1:], logged) if logged is not None else []


def values_shown(e: ast.AST) -> list[ast.expr]:
    if isinstance(e, ast.FormattedValue):
        return [e.value] if e.format_spec is None else []
    if isinstance(e, ast.Compare):
        return [e.left] if isinstance(e.ops[0], ast.Is | ast.IsNot) else []
    return e.args if isinstance(e, ast.Call) and called_name(e) in SHOWING else template_shown(e)


def parts_shown(e: ast.AST) -> list[ast.AST]:
    held = [e.body, e.orelse] if isinstance(e, ast.IfExp) else children(e) if isinstance(e, PARTS) else []
    return [e, *(part for inner in held for part in parts_shown(inner))]


def printed_in(scope: ast.AST) -> list[ast.AST]:
    shown = [e for n in walk(scope) if not isinstance(n, ast.Compare) for e in values_shown(n)]
    return [part for e in shown for part in parts_shown(e)]


def prints_variable(scope: ast.AST, name: str) -> bool:
    return any(isinstance(part, ast.Name) and part.id == name for part in printed_in(scope))


def makes_float(e: ast.AST) -> bool:
    if isinstance(e, ast.BinOp):
        return isinstance(e.op, ast.Div) or makes_float(e.left) or makes_float(e.right)
    return isinstance(e, ast.Constant) and isinstance(e.value, float)


def worked_with(tree: ast.Module) -> set[ast.AST]:
    plain = {e for e in printed_in(tree) if isinstance(e, ast.BinOp | ast.UnaryOp) and not makes_float(e)}
    work = [n for n in walk(tree) if isinstance(n, ast.BinOp | ast.UnaryOp | ast.Compare | ast.AugAssign)]
    sums = [n for n in work if n not in plain]
    formatted = [n for n in walk(tree) if isinstance(n, ast.FormattedValue) and n.format_spec is not None]
    return {part for n in [*sums, *formatted] for part in children(n)}


def names_given(scope: ast.AST, fits: Callable[[ast.expr], bool]) -> set[str]:
    given = [s for s in walk(scope) if isinstance(s, ast.Assign | ast.AnnAssign)]
    return {name for s in given if s.value and fits(s.value) and (name := assigned_name(s)) is not None}


def holds_row(value: ast.expr, row: Position) -> bool:
    return any(isinstance(n, ast.Tuple) and start(n) == row for n in walk(value))


def column_stays_inside(tree: ast.Module, row: Position, column: int) -> bool:
    tables = names_given(tree, lambda value: holds_row(value, row))
    loops = [n for n in walk(tree) if isinstance(n, ast.For | ast.comprehension)]
    over = [n for n in loops if holds_row(n.iter, row) or (isinstance(n.iter, ast.Name) and n.iter.id in tables)]
    parts = [n.target.elts[column] for n in over if isinstance(n.target, ast.Tuple) and column < len(n.target.elts)]
    names = {part.id for part in parts if isinstance(part, ast.Name)}
    read = [n for n in walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
    apart, looped = worked_with(tree), {n.iter for n in over}
    inside = all(n in apart if n.id in names else n in looped for n in read if n.id in names or n.id in tables)
    return inside and len(names) > 0 and len(parts) == len(over)


def shelf_around(tree: ast.Module, display: Position) -> tuple[Position, int]:
    values = {id(part): n for n in walk(tree) if isinstance(n, SHELVES) for part in children(n)}
    held = next((n for n in walk(tree) if start_of_shelf(n) == display), None)
    depth = 1
    while held is not None and id(held) in values:
        held, depth = values[id(held)], depth + 1
    outer = None if held is None else start_of_shelf(held)
    return outer or display, depth


def item_read(e: ast.expr, depth: int) -> ast.expr | None:
    for _ in range(depth):
        if not isinstance(e, ast.Subscript):
            return None
        e = e.value
    return e


def items_stay_inside(tree: ast.Module, display: Position) -> bool:
    outer, depth = shelf_around(tree, display)
    tables = names_given(tree, lambda value: start(value) == outer and isinstance(value, SHELVES))
    held = [n for n in walk(tree) if start_of_shelf(n) == outer or (isinstance(n, ast.Name) and n.id in tables)]
    apart = worked_with(tree)
    loops = [n for n in walk(tree) if isinstance(n, ast.For | ast.comprehension) and n.iter in held and depth == 1]
    names = {n.target.id for n in loops if isinstance(n.target, ast.Name)}
    read = [n for n in walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in names]
    counted = {a for n in walk(tree) if isinstance(n, ast.Call) and called_name(n) in ("len", "sum") for a in n.args}
    items = {item_read(n, depth) for n in apart if isinstance(n, ast.expr)}
    kept = {s.value for s in walk(tree) if isinstance(s, ast.Assign | ast.AnnAssign) and assigned_name(s) in tables}
    tests = [n for n in walk(tree) if isinstance(n, ast.Compare) and isinstance(n.ops[0], ast.In | ast.NotIn)]
    looked = {n.comparators[0] for n in tests}
    inside = {*counted, *items, *kept, *looked, *(n.iter for n in loops if isinstance(n.target, ast.Name))}
    stored = {n for n in held if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return all(n in inside or n in stored for n in held) and all(n in apart for n in read)


def start_of_shelf(n: ast.AST) -> Position | None:
    return start(n) if isinstance(n, SHELVES) else None


def function_at(tree: ast.Module, place: Position) -> ast.AST:
    path = function_path(tree, place)
    return path[0].parent if path else tree


def prints_result(tree: ast.Module, place: Position, text: str) -> bool:
    scope = function_at(tree, place)
    if any(isinstance(part, ast.Call) and start(part) == place for part in printed_in(scope)):
        return True
    names = names_given(scope, lambda value: start(value) == place and tree_text(value) == text)
    return any(prints_variable(scope, name) for name in names)


def may_stay_whole(tree: ast.Module, target: ast.Name) -> bool:
    path = function_path(tree, start(target))
    around = [step.parent for step in path_to(tree, start(target))]
    inside = around[around.index(path[0].parent) :] if path else around
    chosen = any(isinstance(n, ast.If) for n in inside) and not any(isinstance(n, LOOPS) for n in inside)
    return chosen and prints_variable(function_at(tree, start(target)), target.id)
