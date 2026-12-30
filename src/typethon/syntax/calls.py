import ast
from itertools import takewhile
from typing import TypeGuard

from typethon.syntax.expressions import display_items, impure
from typethon.syntax.walk import Transformer, walk

STREAM_CALL = "$std_stream"
BUFFERS = (3, 4, 5, 12, 13, 14)


def has_keyword(call: ast.Call, name: str) -> bool:
    return any(k.arg == name for k in call.keywords)


def call_args(e: ast.Call) -> list[ast.expr]:
    return [*e.args, *(kw.value for kw in e.keywords)]


def steps_of(node: ast.AST) -> list[ast.Call | ast.Await | ast.NamedExpr]:
    return [n for n in walk(node) if isinstance(n, ast.Call | ast.Await | ast.NamedExpr)]


def named_argument(source: str, given: ast.expr, i: int) -> str:
    at = (given.lineno, given.col_offset)
    for call in walk(ast.parse(source)) if given.lineno > 0 else ():
        if not isinstance(call, ast.Call):
            continue
        for k in call.keywords:
            if k.arg is not None and (k.value.lineno, k.value.col_offset) == at:
                return f"argument `{k.arg}`"
        for n, a in enumerate(call.args):
            if (a.lineno, a.col_offset) == at:
                return f"argument {n + 1}"
    return f"argument {i + 1}"


def keyword_items(keywords: list[ast.keyword]) -> dict[str, ast.expr] | None:
    items = {kw.arg: kw.value for kw in keywords if kw.arg is not None}
    return items if len(items) == len(keywords) else None


def method_call(e: ast.expr) -> tuple[ast.Call, ast.Attribute] | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute):
        return e, e.func
    return None


def called_name(e: ast.AST) -> str | None:
    return e.func.id if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) else None


def is_method(e: ast.Call, name: str) -> bool:
    return isinstance(e.func, ast.Attribute) and e.func.attr == name


def called_on(e: ast.AST, method: str) -> ast.expr | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == method:
        return e.func.value
    return None


def starred(args: list[ast.expr]) -> bool:
    return any(isinstance(a, ast.Starred) for a in args)


def before_star(e: ast.Call) -> list[ast.expr]:
    return list(takewhile(lambda a: not isinstance(a, ast.Starred), e.args))


def calls_builtin(e: ast.expr, name: str) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == name


def empty_set(e: ast.expr, names: tuple[str, ...] = ("set", "frozenset")) -> bool:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in names and not call_args(e)


def empty_display(e: ast.expr) -> bool:
    return (isinstance(e, ast.List) and not e.elts) or (isinstance(e, ast.Dict) and not e.keys)


def empty_table(e: ast.expr) -> bool:
    return empty_display(e) or empty_set(e, ("set",))


def frozen_items(e: ast.expr) -> list[ast.expr] | None:
    if not isinstance(e, ast.Call) or called_name(e) != "frozenset" or len(e.args) != 1:
        return None
    return display_items(e.args[0]) or None


def runs_code(e: ast.expr) -> bool:
    return impure(e) and not empty_table(e)


def calls_hidden(e: ast.Call, prefix: str) -> bool:
    return (called_name(e) or "").startswith(prefix)


def reads_bytes(stream: ast.Call) -> bool:
    return isinstance(stream.args[0], ast.Constant) and stream.args[0].value in BUFFERS


def gives_stream(e: ast.AST | None) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and len(e.args) == 1 and called_name(e.args[0]) == STREAM_CALL


def sole_argument(call: ast.Call, alone: bool = True) -> ast.expr | None:
    if len(call.args) != 1 or isinstance(call.args[0], ast.Starred) or (alone and call.keywords):
        return None
    return call.args[0]


def sole_arg(node: ast.Call) -> ast.expr | None:
    return node.args[0] if len(node.args) == 1 else None


def keyword_values(node: ast.Call) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in node.keywords if k.arg is not None}


def visit_arguments(visitor: Transformer, call: ast.Call) -> None:
    call.args = [visitor.visit(a) for a in call.args]
    for kw in call.keywords:
        kw.value = visitor.visit(kw.value)


def awaited_call(e: ast.expr) -> ast.Call | None:
    return e.value if isinstance(e, ast.Await) and isinstance(e.value, ast.Call) else None


def calls_within(node: ast.AST) -> list[ast.Call]:
    return [n for n in walk(node) if isinstance(n, ast.Call)]


def viewed_result(e: ast.expr) -> ast.Attribute | None:
    view = method_call(e)
    if view is None or view[1].attr not in ("items", "values") or not isinstance(view[1].value, ast.Call):
        return None
    return view[1]


def viewed(e: ast.expr, views: tuple[str, ...]) -> ast.expr | None:
    call = method_call(e)
    return call[1].value if call is not None and call[1].attr in views and not call[0].args else None
