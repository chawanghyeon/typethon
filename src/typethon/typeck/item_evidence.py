import ast

from typethon.middle.types import FLOAT, INT, NONE, STR, Type
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import literal_type_name, same_expression
from typethon.syntax.walk import own_nodes
from typethon.typeck.state import FnCtxt

NAMED: dict[str, Type] = {"int": INT, "float": FLOAT, "str": STR}
MADE: dict[str, Type] = {**NAMED, "len": INT}
PICKED = ("max", "min", "abs")


def item_type_shown(cx: FnCtxt, e: ast.expr) -> Type | None:
    if not isinstance(e, ast.Subscript) or literal_type_name(e.slice) != "str":
        return None
    started, found = False, set[Type]()
    for n in own_nodes(cx.current().node):
        if isinstance(n, ast.AugAssign) and same_expression(n.target, e):
            found |= {FLOAT} if isinstance(n.op, ast.Div) else types_shown(cx, n.value, e)
        elif isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None:
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            if any(same_expression(t, e.value) for t in targets):
                started = True
                found |= types_shown(cx, item_of(n.value, e.slice), e)
            elif any(same_expression(t, e) for t in targets):
                found |= types_shown(cx, n.value, e)
    return joined(found) if started else None


def item_of(value: ast.expr, key: ast.expr) -> ast.expr | None:
    if not isinstance(value, ast.Dict):
        return None
    return next((v for k, v in zip(value.keys, value.values, strict=True) if same_expression(k, key)), None)


def joined(found: set[Type]) -> Type | None:
    if found == {INT, FLOAT}:
        return FLOAT
    return found.pop() if len(found) == 1 and found <= {INT, FLOAT, STR} else None


def type_shown(cx: FnCtxt, value: ast.expr, place: ast.expr) -> Type | None:
    return joined(types_shown(cx, value, place))


def types_shown(cx: FnCtxt, value: ast.expr | None, place: ast.expr) -> set[Type]:
    if value is None or same_expression(value, place):
        return {NONE} if value is None else set()
    parts = chosen_parts(value)
    if parts:
        return set[Type]().union(*(types_shown(cx, part, place) for part in parts))
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Div):
        return {FLOAT}
    name = value.func.id if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) else ""
    return {MADE.get(name) or NAMED.get(literal_type_name(value) or "") or cx.types.get(value, NONE)}


def chosen_parts(value: ast.expr) -> list[ast.expr]:
    if isinstance(value, ast.IfExp):
        return [value.body, value.orelse]
    if isinstance(value, ast.BinOp) and not isinstance(value.op, ast.Div):
        return [value.left, value.right]
    return value.args if any(calls_builtin(value, name) for name in PICKED) and isinstance(value, ast.Call) else []
