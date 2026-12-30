import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError
from typethon.middle.program import Rewrite
from typethon.middle.types import ClassT, DynT, Mode, Type, UnionT, runtime_class, runtime_lineage
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.new_nodes import called, loaded, store_name
from typethon.typeck.narrowing import held_members, path_key
from typethon.typeck.state import FnCtxt

APART = (Code.UNRESOLVED_ATTRIBUTE, Code.MISMATCHED_TYPES, Code.INVALID_CALL)


def read_from(cx: FnCtxt, e: ast.expr, value: ast.expr) -> ast.expr:
    made = cx.bindings.copied(e)
    if isinstance(made, ast.Call) and isinstance(made.func, ast.Name):
        made.args = [cx.bindings.copied(value)]
        return made
    held = made.func if isinstance(made, ast.Call) else made
    assert isinstance(held, ast.Attribute)
    held.value = cx.bindings.copied(value)
    return made


def tested_in_turn(cx: FnCtxt, e: ast.expr, value: ast.expr, union: UnionT) -> ast.expr:
    members = sorted(held_members(cx, value, union), key=lambda m: -len(runtime_lineage(m)))
    local = None if path_key(cx, value) is not None else f"$t{cx.fresh()}"
    held = value if local is None else loaded(local, value)
    made = read_from(cx, e, held)
    for at, member in reversed(list(enumerate(members[:-1]))):
        first = placed(ast.NamedExpr(store_name(local, value), cx.bindings.copied(value)), value) if local else held
        name = placed(ast.Name(runtime_class(member), ast.Load()), e)
        test = called("isinstance", [first if at == 0 else cx.bindings.copied(held), name], e)
        made = placed(ast.IfExp(test, read_from(cx, e, held), made), e)
    write_as(made, e)
    return made


def by_member(cx: FnCtxt, e: ast.expr, value: ast.expr, base: Type, use: Mode) -> Type | None:
    if not isinstance(base, UnionT):
        return None
    known = dict(cx.narrowed)
    for expected in (None, base):
        made = tested_in_turn(cx, e, value, base)
        try:
            t = cx.enter.expr(cx, made, expected, use)
        except CompileError as error:
            if error.diagnostics and error.diagnostics[0].code not in APART:
                raise
            cx.narrowed = dict(known)
            continue
        cx.rewrites[e] = Rewrite(made)
        return t
    return None


def results(cx: FnCtxt, e: ast.expr) -> set[Type]:
    return results(cx, e.body) | results(cx, e.orelse) if isinstance(e, ast.IfExp) else {cx.types[e]}


def of_each_member(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
    made = cx.rewrites[e].call if e in cx.rewrites else None
    if not isinstance(expected, UnionT) or not isinstance(t, ClassT | DynT) or not isinstance(made, ast.IfExp):
        return t
    if not results(cx, made) <= set(expected.members):
        return t
    again = cx.bindings.copied(made)
    cx.rewrites[e] = Rewrite(again)
    return cx.enter.expr(cx, again, expected, use)
