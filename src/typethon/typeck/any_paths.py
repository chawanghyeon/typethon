import ast

from typethon.middle.program import Rewrite
from typethon.middle.types import INT, JSON_VALUE, JSONV, STR, Kind, ListT, Mode, OptT, Type, json_shaped, present
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import is_place
from typethon.syntax.new_nodes import called, entries_given
from typethon.typeck.arguments import read_again
from typethon.typeck.iteration import kept_view
from typethon.typeck.lineage import record_names
from typethon.typeck.method_calls import base_type, operator_call
from typethon.typeck.narrowing import WHOLE, is_opened
from typethon.typeck.places import variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable

Path = list[str | None]
WITHIN, OWN = "within_", "any_"
VIEWS = ("keys", "values", "items")
POPS = {0: "pop_last", 1: "pop"}
PARTS, ROWS, SPLIT, GIVEN, KEPT, KEY = (
    "$json_parts",
    "$json_rows",
    "$json_split",
    "$json_given",
    "$json_kept",
    "$json_key",
)


def key_step(key: ast.expr) -> str | None:
    if isinstance(key, ast.Tuple):
        return key_step(key.elts[0]) if key.elts else None
    return source_text(key) if isinstance(key, ast.Constant) else None


def steps_of(e: ast.expr) -> Path:
    if isinstance(e, ast.Name):
        return [e.id]
    if isinstance(e, ast.Attribute):
        outer, step = steps_of(e.value), f".{e.attr}"
    elif isinstance(e, ast.Subscript):
        outer, step = steps_of(e.value), key_step(e.slice)
    else:
        call = method_call(e)
        if call is None or call[1].attr not in ("get", "values", "items"):
            return []
        args = call[0].args
        outer, step = steps_of(call[1].value), key_step(args[0]) if args else None
    return [*outer, step] if outer else []


def plain_key(cx: FnCtxt, e: ast.expr) -> bool:
    known = variable_place(cx, e) if isinstance(e, ast.Name) else None
    return isinstance(e, ast.Constant | ast.JoinedStr) or known in (STR, INT)


def key_part(cx: FnCtxt, e: ast.Subscript) -> ast.expr:
    key = e.slice
    if e in cx.entered and isinstance(key, ast.Tuple):
        key, other = key.elts
        return wrapped([key if plain_key(cx, key) else called(KEY, [key], key), other], e)
    return key if plain_key(cx, key) else wrapped([called(KEY, [key], key)], e)


def wrapped(items: list[ast.expr], e: ast.expr) -> ast.List:
    return placed(ast.List(items, ast.Load()), e)


def path_within(cx: FnCtxt, e: ast.expr) -> tuple[ast.expr, ast.expr] | None:
    keys: list[ast.expr] = []
    while isinstance(e, ast.Subscript) and not isinstance(e.slice, ast.Slice) and variable_place(cx, e) is None:
        keys.insert(0, key_part(cx, e))
        e = e.value
    if not keys or not is_place(e) or variable_place(cx, e) != JSONV:
        return None
    return e, keys[0] if len(keys) == 1 and not isinstance(keys[0], ast.List) else wrapped(keys, e)


def item_change_within(cx: FnCtxt, target: ast.expr, name: str, values: list[ast.expr]) -> bool:
    if JSON_VALUE not in cx.classes or not isinstance(target, ast.Subscript) or isinstance(target.slice, ast.Slice):
        return False
    found = path_within(cx, target.value)
    if found is None:
        return False
    call, _ = operator_call(cx, target, f"${WITHIN}{name}", [*found, target.slice, *values], JSONV)
    cx.rewrites[target] = Rewrite(call)
    if values:
        cx.reflected.add(call)
    return True


def any_entry(cx: FnCtxt, e: ast.Subscript) -> Type:
    assert isinstance(e.slice, ast.Tuple)
    found = path_within(cx, e.value) or (e.value,)
    method = f"${OWN if len(found) == 1 else WITHIN}setdefault"
    call, t = operator_call(cx, e, method, [*found, *e.slice.elts], JSONV)
    cx.uses[e.value], cx.rewrites[e] = Mode.INOUT, Rewrite(call)
    return t


def any_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    if recv != JSONV:
        return None
    if f.attr in VIEWS and e not in cx.pinned:
        raise kept_view([e])
    if f.attr == "update" and e.keywords:
        e.args, e.keywords = [entries_given(e.args, e)], []
    name = POPS.get(len(e.args), "pop_or") if f.attr == "pop" else f.attr
    found = path_within(cx, f.value) if f"{JSON_VALUE}.${WITHIN}{name}" in cx.funcs else None
    method = f"${OWN}{name}" if found is None else f"${WITHIN}{name}"
    if f"{JSON_VALUE}.{method}" not in cx.funcs:
        return None
    base, *path = [f.value] if found is None else found
    call, t = operator_call(cx, e, method, [base, *path, *e.args], JSONV)
    if name != "count":
        cx.uses[f.value] = Mode.INOUT
    cx.rewrites[e] = Rewrite(call)
    return t


def null_as_any(cx: FnCtxt, e: ast.expr) -> ast.expr:
    return called(GIVEN, [read_again(cx, e)], e)


def any_owned(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
    if t == OptT(JSONV) and use is not Mode.INOUT and e not in cx.hinted and wants_json(cx, expected):
        call = null_as_any(cx, e)
        cx.enter.expr(cx, call, None, Mode.READ)
    elif t == OptT(JSONV) and use is Mode.OWN and e in cx.lookups:
        call = called(KEPT, [read_again(cx, e), placed(ast.Constant(not of_new_value(cx, e)), e)], e)
        cx.enter.expr(cx, call, None, Mode.READ)
    elif t == JSONV and use is Mode.OWN and not is_opened(cx, e) and (method := taken_by(cx, e, expected)) is not None:
        again = read_again(cx, e)
        cx.kept[again] = WHOLE
        cx.enter.expr(cx, again, None, Mode.READ)
        call, _ = operator_call(cx, e, method, [again], JSONV)
    else:
        return t
    cx.lookups.discard(e)
    cx.rewrites[e] = Rewrite(call)
    return cx.types[call]


def of_new_value(cx: FnCtxt, e: ast.expr) -> bool:
    call = method_call(e)
    return call is not None and isinstance(call[1].value, ast.Call) and call[1].value not in cx.lookups


def looped_any(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return var is not None and var.kind is Kind.LOOP and var.type == JSONV


def taken_by(cx: FnCtxt, e: ast.expr, expected: Type | None) -> str | None:
    if stands_in_place(cx, e):
        return "$alias"
    if expected in (None, JSONV) and looped_any(cx, e):
        cx.any_copied.append((e, False))
        return "$alias"
    return "$own_copy" if isinstance(e, ast.Subscript) and not steps_of(e) else None


def wants_json(cx: FnCtxt, expected: Type | None) -> bool:
    wanted = present(expected)
    return expected == JSONV or (wanted is not None and wanted != JSONV and json_shaped(wanted, record_names(cx)))


def stands_in_place(cx: FnCtxt, e: ast.expr) -> bool:
    return e in cx.lookups or (isinstance(e, ast.Subscript) and variable_place(cx, e) is not None)


def any_rows(cx: FnCtxt, it: ast.expr, wanted: int) -> ast.expr | None:
    t = base_type(cx, it) if ROWS in cx.funcs else None
    name = ROWS if t == JSONV else SPLIT if t == ListT(JSONV) else None
    return None if name is None else called(name, [it, placed(ast.Constant(wanted), it)], it)


def any_parts(cx: FnCtxt, value: ast.expr, wanted: int) -> ast.expr:
    if PARTS not in cx.funcs or isinstance(value, ast.Tuple | ast.List):
        return value
    given = [value, placed(ast.Constant(wanted), value)]
    return called(PARTS, given, value) if base_type(cx, value) == JSONV else value
