import ast

from typethon.middle.program import Rewrite
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, STR, DictT, ListT, Mode, OptT, Type, immutable, present
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import impure, int_literal, is_none
from typethon.syntax.new_nodes import is_present, loaded, store_name
from typethon.typeck.lineage import method_named, of_library
from typethon.typeck.method_calls import base_type, rewrite_as
from typethon.typeck.param_evidence import literal_type
from typethon.typeck.places import settled, variable_place
from typethon.typeck.state import FnCtxt

PLAIN = (BOOL, BYTES, FLOAT, INT, STR)


def value_held(cx: FnCtxt, recv: Type) -> Type | None:
    if isinstance(recv, DictT):
        return recv.value
    callee = method_named(cx, recv, "get")
    if callee is None or len(callee.params) != 3 or not of_library(callee):
        return None
    return present(callee.params[-1].type) or callee.params[-1].type


def is_read(e: ast.expr) -> bool:
    call = method_call(e)
    return call is not None and call[1].attr == "get" and len(call[0].args) == 2 and not call[0].keywords


def given_type(cx: FnCtxt, held: Type | None, default: ast.expr) -> Type | None:
    place = None if held is None or not immutable(held) else variable_place(cx, default)
    if isinstance(place, OptT) and place.inner == held:
        return place
    given = None if held not in PLAIN else literal_type(cx, default)
    return given if given in PLAIN and given != held and (given, held) != (INT, FLOAT) else None


def get_or_other(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    held = value_held(cx, recv) if is_read(e) else None
    if held is None or given_type(cx, held, e.args[1]) is None:
        return None
    local = f"$t{cx.fresh()}"
    read = placed(ast.Call(f, e.args[:1], []), e)
    test = is_present(placed(ast.NamedExpr(store_name(local, e), read), e), e)
    made = placed(ast.IfExp(test, loaded(local, e), e.args[1]), e)
    cx.enter.expr(cx, made, None, Mode.OWN)
    return rewrite_as(cx, e, Rewrite(made))


def first_or_none(cx: FnCtxt, e: ast.Attribute | ast.Subscript, use: Mode) -> Type | None:
    if isinstance(e, ast.Attribute) or not isinstance(e.ctx, ast.Load) or int_literal(e.slice) != 0:
        return None
    call = method_call(e.value) if is_read(e.value) else None
    if call is None:
        return None
    (key, given), held = call[0].args, call[1].value
    if not isinstance(given, ast.List) or list(map(is_none, given.elts)) != [True]:
        return None
    recv = base_type(cx, held)
    if not isinstance(recv, DictT) or not isinstance(recv.value, ListT) or impure(key) or not settled(cx, held):
        return None
    test = placed(ast.Compare(key, [ast.In()], [held]), e)
    entry = placed(ast.Subscript(cx.bindings.copied(held), cx.bindings.copied(key), ast.Load()), e.value)
    made = placed(ast.IfExp(test, placed(ast.Subscript(entry, e.slice, ast.Load()), e), given.elts[0]), e)
    cx.enter.expr(cx, made, None, use)
    return rewrite_as(cx, e, Rewrite(made))
