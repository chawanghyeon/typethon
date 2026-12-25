import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.callables import called_future
from typethon.middle.program import Func, FunctionValue
from typethon.middle.types import NONE, SLEEP, CoroT, Prim, Type
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import access_path, named
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt

UNCHANGING = ast.Constant | ast.JoinedStr | ast.Tuple | ast.List | ast.Set | ast.Dict | FunctionValue
DEFINED = help_only("write an `async def` that awaits it, and pass that function")


def lambda_call(node: ast.FunctionDef) -> ast.expr | None:
    held = node.body[0]
    value = held.value if isinstance(held, ast.Return | ast.Expr) else None
    return value.value if isinstance(value, ast.Await) else value


def awaited_body(node: ast.FunctionDef, result: Type) -> list[ast.stmt]:
    call = lambda_call(node)
    if not isinstance(call, ast.Call):
        message = "a lambda that gives a coroutine is a call of an `async def`"
        raise error_at(call or node.body[0], Code.INVALID_ASYNC, message, DEFINED)
    waited = placed(ast.Await(call), call)
    return [placed(ast.Expr(waited) if result == NONE else ast.Return(waited), node.body[0])]


def check_starts_late(cx: FnCtxt, func: Func) -> None:
    call = lambda_call(func.node) if func.coroutine else None
    t = None if call is None else cx.types.get(call)
    if not isinstance(call, ast.Call) or t is None:
        return
    if not isinstance(t, CoroT) or (t.builtin and t != SLEEP and called_future(t) is None):
        text = f"`{source_text(call)}` starts its work when it is called, and a coroutine when it is awaited"
        raise error_at(call, Code.INVALID_ASYNC, text, DEFINED)
    parts = [called_part(call, t), *call.args, *(k.value for k in call.keywords)]
    late = next((n for p in parts for n in walk(p) if isinstance(n, ast.expr) and not unchanging(cx, func, n)), None)
    if late is not None:
        raise error_at(
            late,
            Code.INVALID_ASYNC,
            f"CPython works out `{source_text(late)}` when the lambda is called, and typethon when its coroutine is "
            "awaited",
            DEFINED,
        )


def called_part(call: ast.Call, t: CoroT) -> ast.expr:
    held = call.func.value if isinstance(call.func, ast.Attribute) else None
    return call.func if held is None or called_future(t) is not None else held


def of_module(func: Func, e: ast.expr, names: Container[str]) -> bool:
    return named(e, names) and e.id not in {p.name for p in func.params}


def unchanging(cx: FnCtxt, func: Func, e: ast.expr) -> bool:
    if isinstance(e, ast.Name):
        return not of_module(func, e, cx.module.rebound)
    if isinstance(e, ast.Attribute):
        members = (cx.funcs.get(f"{name}.{e.attr}") for name in cx.classes)
        computed = any(member is not None and member.decorator == "property" for member in members)
        return not computed and not of_module(func, access_path(e)[0], cx.module.values)
    if isinstance(e, ast.FormattedValue):
        return isinstance(cx.types.get(e.value), Prim)
    if isinstance(e, ast.BinOp):
        plain = all(isinstance(cx.types.get(part), Prim) for part in (e.left, e.right))
        return plain and isinstance(e.op, ast.Add | ast.Sub | ast.Mult)
    return isinstance(e, UNCHANGING)
