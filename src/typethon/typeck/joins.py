import ast

from typethon.middle.callables import callable_of
from typethon.middle.types import (
    JSONV,
    NONE,
    BoxFnT,
    ClassT,
    DynT,
    Mode,
    OptT,
    Type,
    equal_number,
    members_of,
    present,
)
from typethon.typeck.annotations import converted_fix, union_type
from typethon.typeck.lineage import common_base
from typethon.typeck.state import FnCtxt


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


def either_type(cx: FnCtxt, e: ast.expr, body: Type, orelse: Type) -> Type:
    members = [m for t in (body, orelse) for m in members_of(present(t) or t) if m != NONE]
    absent = any(t == NONE or isinstance(t, OptT) for t in (body, orelse))
    return union_type(cx, e, list(dict.fromkeys(members)), absent)


def branches_joined(cx: FnCtxt, e: ast.IfExp, body: Type, orelse: Type) -> Type | None:
    inner = [present(t) or t for t in (body, orelse)]
    numbers = all(equal_number(t) for t in inner)
    if numbers or JSONV in inner or converted_fix(e.orelse, orelse, body) or converted_fix(e.body, body, orelse):
        return None
    return item_joined(cx, body, orelse) or either_type(cx, e, body, orelse)
