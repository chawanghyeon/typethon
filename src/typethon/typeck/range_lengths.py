import ast

from typethon.middle.types import INT, Type
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin, sole_argument
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import Uses, define

LENGTH = """def ttw__length(start: int, stop: int, step: int) -> int:
    if step == 0:
        raise ValueError("range() arg 3 must not be zero")
    if (stop > start) != (step > 0) or stop == start:
        return 0
    return (stop - start - 1) // step + 1 if step > 0 else (start - stop - 1) // -step + 1
"""


def range_length(cx: FnCtxt, e: ast.Call) -> Type | None:
    given = sole_argument(e)
    if not isinstance(given, ast.Call) or not calls_builtin(given, "range") or given.keywords:
        return None
    if not 1 <= len(given.args) <= 3 or any(isinstance(a, ast.Starred) for a in given.args):
        return None
    zero, one = (placed(ast.Constant(n), e) for n in (0, 1))
    bounds = [zero, *given.args] if len(given.args) == 1 else given.args
    name = define(Uses(cx, e), "$range_length", LENGTH, [INT] * 3)
    return rewritten_call(cx, e, called(name, [*bounds, one][:3], e))
