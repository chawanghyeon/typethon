import ast
import sys

from typethon.middle.types import BYTES, INT, STR, Mode, OptT, Type
from typethon.syntax.astutil import placed, put_for
from typethon.syntax.expressions import int_literal, is_none, leaves
from typethon.syntax.new_nodes import is_present
from typethon.typeck.arguments import read_argument, require_type
from typethon.typeck.places import reads_of
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import held_read

Default = int | str | bytes
KINDS: dict[type, Type] = {int: INT, str: STR, bytes: BYTES}


def read_or_none(cx: FnCtxt, given: list[ast.expr], i: int, t: Type, what: str) -> Type:
    wanted = OptT(t) if any(map(is_none, leaves(given[i]))) else t
    got = read_argument(cx, given, i, (wanted, Mode.READ))
    return got if got == OptT(t) else require_type(cx, given[i], got, t, (i, what))


def with_default(a: ast.expr, default: Default) -> ast.expr:
    if is_none(a):
        return placed(ast.Constant(default), a)
    if not isinstance(a, ast.IfExp):
        return a
    return placed(ast.IfExp(a.test, with_default(a.body, default), with_default(a.orelse, default)), a)


def filled_bounds(cx: FnCtxt, part: ast.Slice) -> None:
    step = None if part.step is None else int_literal(part.step)
    if part.step is not None and (step is None or step <= 0):
        return
    for name, default in (("lower", 0), ("upper", sys.maxsize)):
        bound = getattr(part, name)
        none = bound is not None and any(map(is_none, leaves(bound)))
        if none or (bound is not None and cx.enter.expr(cx, bound, INT, Mode.READ) == OptT(INT)):
            given = [bound]
            read_or_default(cx, given, 0, default, "a slice")
            setattr(part, name, given[0])


def read_or_default(cx: FnCtxt, given: list[ast.expr], i: int, default: Default, what: str) -> None:
    t, source = KINDS[type(default)], given[i]
    a = given[i] = put_for(with_default(source, default), source)
    if read_or_none(cx, given, i, t, what) == t:
        return
    tested, held = reads_of(cx, a, 2) if isinstance(a, ast.Name | ast.Attribute) else held_read(cx, a, 2)
    chosen = placed(ast.IfExp(is_present(tested, a), held, placed(ast.Constant(default), a)), a)
    given[i] = put_for(chosen, source)
    require_type(cx, given[i], read_argument(cx, given, i, (t, Mode.READ)), t, (i, what))
