import ast

from typethon.middle.types import JSONV, STR, DictT, ListT, Mode, Type
from typethon.syntax.new_nodes import called
from typethon.typeck.places import is_variable_place, variable_place
from typethon.typeck.state import FnCtxt

LENT: dict[type, str] = {ListT: "$json_lent_rows", DictT: "$json_lent_table"}


def holds_any(t: Type | None) -> bool:
    return t == DictT(STR, JSONV) or (type(t) is ListT and t == ListT(JSONV))


def lent_any(cx: FnCtxt, source: ast.expr, t: Type | None) -> ast.expr | None:
    if t is None or not holds_any(t) or not is_variable_place(cx, source) or variable_place(cx, source) != t:
        return None
    cx.any_copied.append((source, True))
    return called(LENT[type(t)], [source], source)


def read_as_lent(cx: FnCtxt, source: ast.expr, t: Type | None, use: Mode = Mode.OWN) -> ast.expr:
    made = lent_any(cx, source, t)
    if made is None:
        return source
    cx.enter.expr(cx, made, None, use)
    return made
