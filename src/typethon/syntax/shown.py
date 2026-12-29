import ast
import re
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
