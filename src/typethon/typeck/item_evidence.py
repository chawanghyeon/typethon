import ast
from typing import TypeGuard

from typethon.middle.types import FLOAT, INT, NONE, STR, Type
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin, method_call
from typethon.syntax.expressions import literal_type_name, same_expression
from typethon.syntax.walk import own_nodes
from typethon.typeck.state import FnCtxt

NAMED: dict[str, Type] = {"int": INT, "float": FLOAT, "str": STR}
MADE: dict[str, Type] = {**NAMED, "len": INT}
PICKED = ("max", "min", "abs")


def item_type_shown(cx: FnCtxt, e: ast.expr) -> Type | None:
    return kept_type_shown(cx, e) or row_type_shown(cx, e) if reads_key(e) else None


def reads_key(e: ast.expr) -> TypeGuard[ast.Subscript]:
    return isinstance(e, ast.Subscript) and literal_type_name(e.slice) == "str"


def text_default(e: ast.expr) -> bool:
    call = method_call(e)
    given = call[0].args if call is not None and call[1].attr == "get" else []
    return len(given) == 2 and literal_type_name(given[1]) == "str"


def kept_type_shown(cx: FnCtxt, e: ast.Subscript) -> Type | None:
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


def looped_rows(cx: FnCtxt, e: ast.expr) -> ast.expr | None:
    if not isinstance(e, ast.Name):
        return None
    loops = [n for n in own_nodes(cx.current().node) if isinstance(n, ast.For | ast.comprehension)]
    same = (n.iter for n in loops if isinstance(n.target, ast.Name) and cx.bindings.key(n.target) == cx.bindings.key(e))
    source = next(same, None)
    hidden = dict(keyed.hidden for keyed in cx.keyed.values() if keyed.hidden is not None)
    return hidden.get(source.id, source) if isinstance(source, ast.Name) else source


def rows_given(n: ast.AST, rows: ast.expr) -> list[ast.expr] | None:
    call = method_call(n) if isinstance(n, ast.Call) else None
    if call is not None and same_expression(call[1].value, rows):
        added: dict[str, list[ast.expr]] = {"append": call[0].args, "extend": [call[0]], "insert": [call[0]]}
        return added.get(call[1].attr)
    if not isinstance(n, ast.Assign | ast.AnnAssign | ast.AugAssign) or n.value is None:
        return None
    targets = n.targets if isinstance(n, ast.Assign) else [n.target]
    if not any(same_expression(target, rows) for target in targets):
        return None
    if isinstance(n.value, ast.List):
        return n.value.elts
    return [n.value.elt if isinstance(n.value, ast.ListComp) else n.value]


def row_types(cx: FnCtxt, row: ast.expr, e: ast.Subscript) -> set[Type]:
    if isinstance(row, ast.Dict) and None not in row.keys:
        held = item_of(row, e.slice)
        return set() if held is None else types_shown(cx, held, e)
    if not isinstance(row, ast.Name):
        return {NONE}
    return {kept_type_shown(cx, placed(ast.Subscript(row, e.slice, ast.Load()), e)) or NONE}


def types_stored(cx: FnCtxt, n: ast.Assign | ast.AugAssign, e: ast.Subscript) -> set[Type]:
    stored = n.targets if isinstance(n, ast.Assign) else [n.target]
    if not any(reads_key(t) and same_expression(t.slice, e.slice) for t in stored):
        return set()
    divided = isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Div)
    return {FLOAT} if divided else types_shown(cx, n.value, e)


def row_type_shown(cx: FnCtxt, e: ast.Subscript) -> Type | None:
    rows, started, found = looped_rows(cx, e.value), False, set[Type]()
    if not isinstance(rows, ast.Name):
        return None
    for n in own_nodes(cx.current().node):
        given = rows_given(n, rows)
        started = started or (given is not None and isinstance(n, ast.Assign | ast.AnnAssign))
        for row in given or []:
            found |= row_types(cx, row, e)
        found |= types_stored(cx, n, e) if isinstance(n, ast.Assign | ast.AugAssign) else set()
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
