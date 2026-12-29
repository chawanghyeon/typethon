import ast
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Fix, help_only
from typethon.middle.callables import callable_of
from typethon.middle.contracts import typed_target
from typethon.middle.types import (
    BYTES,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    ListT,
    Mode,
    OptT,
    Type,
    equal_number,
    json_native,
    members_of,
    present,
)
from typethon.syntax.astutil import stands_for, tree_text
from typethon.syntax.calls import empty_table
from typethon.syntax.expressions import impure
from typethon.syntax.walk import own_nodes
from typethon.typeck.annotations import converted_fix, union_type
from typethon.typeck.lineage import common_base
from typethon.typeck.state import FnCtxt

PLAIN = {STR, INT, FLOAT, BYTES}


def optional_of(one: Type, other: Type) -> Type | None:
    for whole, maybe in ((one, other), (other, one)):
        if isinstance(maybe, OptT) and maybe == OptT(whole):
            return maybe
    return None


def based(cx: FnCtxt, one: Type, other: Type) -> Type | None:
    inner = [present(t) or t for t in (one, other)]
    if not all(isinstance(t, ClassT | DynT) for t in inner):
        return None
    base = common_base(cx, inner)
    return OptT(base) if base is not None and any(isinstance(t, OptT) for t in (one, other)) else base


def widest_contract(one: Type, other: Type) -> Type | None:
    if not isinstance(one, BoxFnT) or not isinstance(other, BoxFnT):
        return None
    if (one.sig.params, one.sig.ret) != (other.sig.params, other.sig.ret):
        return None
    pairs = list(zip(one.sig.modes, other.sig.modes, strict=True))
    if any(mine is not given and Mode.READ not in (mine, given) for mine, given in pairs):
        return None
    modes = [given if mine is Mode.READ else mine for mine, given in pairs]
    return BoxFnT(callable_of(list(zip(one.sig.params, modes, strict=True)), one.sig.ret))


def item_joined(cx: FnCtxt, one: Type, other: Type) -> Type | None:
    return None if one == other else optional_of(one, other) or based(cx, one, other) or widest_contract(one, other)


def checked_any(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, ast.IfExp):
        return checked_any(cx, e.body) or checked_any(cx, e.orelse)
    return present(cx.widened.get(e)) == JSONV


def any_beside(cx: FnCtxt, value: ast.expr, one: Type) -> bool:
    return present(one) != JSONV and json_native(one) and checked_any(cx, value)


def value_joined(cx: FnCtxt, value: ast.expr, one: Type, other: Type) -> Type | None:
    return JSONV if any_beside(cx, value, one) else item_joined(cx, one, other)


def either_type(cx: FnCtxt, e: ast.expr, body: Type, orelse: Type) -> Type:
    members = [m for t in (body, orelse) for m in members_of(present(t) or t) if m != NONE]
    absent = any(t == NONE or isinstance(t, OptT) for t in (body, orelse))
    return union_type(cx, e, list(dict.fromkeys(members)), absent)


def wider_items(cx: FnCtxt, listed: ast.expr, one: Type, other: Type) -> Fix | None:
    parts = {part for t in (one, other) for part in members_of(present(t) or t)} - {NONE}
    if not isinstance(listed, ast.Name) or not parts <= PLAIN or {INT, FLOAT} <= parts:
        return None
    name = cx.bindings.key(listed)
    given = [n for n in own_nodes(cx.current().node) if isinstance(n, ast.Assign) and stores(cx, n, name)]
    if len(given) != 1 or not empty_table(given[0].value):
        return None
    found = typed_target(cx.errors, given[0].targets[0], ListT(either_type(cx, listed, one, other)))
    return replace(found, applicability=Applicability.UNSAFE)


def stores(cx: FnCtxt, s: ast.Assign, name: str) -> bool:
    return any(isinstance(t, ast.Name) and cx.bindings.key(t) == name for t in s.targets)


def branches_joined(cx: FnCtxt, e: ast.IfExp, body: Type, orelse: Type) -> Type | None:
    inner = [present(t) or t for t in (body, orelse)]
    numbers = all(equal_number(t) for t in inner)
    if numbers or JSONV in inner or converted_fix(e.orelse, orelse, body) or converted_fix(e.body, body, orelse):
        return None
    return item_joined(cx, body, orelse) or either_type(cx, e, body, orelse)


def sides(e: ast.expr) -> str:
    whole = stands_for(e)
    if not isinstance(whole, ast.BoolOp):
        return "both branches"
    return f"both sides of `{'or' if isinstance(whole.op, ast.Or) else 'and'}`"


def compared_too(e: ast.expr) -> Fix | None:
    whole = stands_for(e)
    if not isinstance(whole, ast.BoolOp) or not isinstance(whole.op, ast.Or):
        return None
    first, *others = whole.values
    if not isinstance(first, ast.Compare) or [type(op) for op in first.ops] != [ast.Eq]:
        return None
    wanted, alone = first.comparators[0], [v for v in others if isinstance(v, ast.Constant)]
    if not isinstance(wanted, ast.Constant) or len(alone) != len(others) or impure(first.left):
        return None
    if any(type(v.value) is not type(wanted.value) for v in alone):
        return None
    tests = [tree_text(ast.Compare(first.left, [ast.Eq()], [v])) for v in (wanted, *alone)]
    return help_only(f"CPython gives the other operand here; to compare each, write `{' or '.join(tests)}`")
