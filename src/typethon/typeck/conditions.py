import ast
from collections.abc import Callable
from types import UnionType
from typing import TypeGuard, TypeVar

from typethon.middle.program import Rewrite
from typethon.middle.types import (
    BOOL,
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    DynT,
    ListT,
    LitT,
    Mode,
    NewT,
    OptT,
    Prim,
    RefinedT,
    SetT,
    Type,
    UnionT,
    VarTupleT,
    immutable,
    is_false,
    joined_literal,
    show,
)
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import compared_pair, is_none, is_not
from typethon.syntax.new_nodes import called, loaded
from typethon.typeck.lineage import no_truth_method
from typethon.typeck.narrowing import (
    MEMBERS,
    ONE_OF,
    changed_elsewhere,
    kill_assigned,
    names_path,
    narrow,
    outlasting,
    path_key,
    possible,
    told_values,
)
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.typed_dict_calls import typed_narrowing

ASSIGNED = ".="
DISPLAYS = ast.Tuple | ast.List | ast.Set
R = TypeVar("R")


def either(a: Type | None, b: Type | None) -> Type | None:
    if a is None or b is None:
        return None
    if isinstance(a, LitT) and isinstance(b, LitT):
        return joined_literal(a, b)
    apart = isinstance(a, NewT) or isinstance(b, NewT)
    return a if a == b and not (apart and show(a) != show(b)) else None


def common(parts: list[Narrowed]) -> Narrowed:
    found: Narrowed = {}
    for name, first in parts[0].items():
        held: Type | None = first
        for part in parts[1:]:
            held = either(held, part.get(name))
        if held is not None:
            found[name] = held
    return found


def merged(cx: FnCtxt, parts: list[Narrowed]) -> Narrowed:
    found = common(parts)
    for key in parts[0].keys() - found.keys():
        var = cx.current().vars.get(key)
        whole = var.type.inner if var is not None and isinstance(var.type, OptT) else None
        if isinstance(whole, UnionT) and all(part.get(key) in (whole, *whole.members) for part in parts):
            found[key] = whole
    return found


def narrow_after(cx: FnCtxt, ends: list[Narrowed | None]) -> None:
    reached = [end for end in ends if end is not None]
    if reached:
        narrow(cx, merged(cx, reached))


def compares_once(test: ast.expr, kinds: UnionType) -> TypeGuard[ast.Compare]:
    return isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], kinds)


def narrowed_to(key: str, left: list[Type]) -> Narrowed:
    if len(left) == 1 and left != [NONE]:
        return {key: left[0]}
    return {f"{key}{MEMBERS}": UnionT(tuple(left))}


def assigned(cx: FnCtxt, e: ast.expr) -> bool:
    return f"{path_key(cx, e)}{ASSIGNED}" in cx.narrowed


def is_truth_call(e: ast.Call) -> bool:
    return called_name(e) == "bool" and len(e.args) == 1


def narrowing(cx: FnCtxt, tested: ast.expr) -> tuple[Narrowed, Narrowed]:
    test = tested.args[0] if isinstance(tested, ast.Call) and is_truth_call(tested) else tested
    if is_not(test):
        when_true, when_false = narrowing(cx, test.operand)
        return when_false, when_true
    if isinstance(test, ast.BoolOp):
        return operands_narrowing(cx, test)
    if test in cx.instance_tests:
        return cx.instance_tests[test]
    if names_path(test) or isinstance(test, ast.NamedExpr):
        return truth_narrowing(cx, test)
    none = none_narrowing(cx, test)
    return none if any(none) else member_narrowing(cx, test) or equal_narrowing(cx, test)


def operands_narrowing(cx: FnCtxt, test: ast.BoolOp) -> tuple[Narrowed, Narrowed]:
    saved, every = dict(cx.narrowed), isinstance(test.op, ast.And)
    held: Narrowed = {}
    left: list[Narrowed] = []
    for value in test.values:
        kill_assigned(cx, [value])
        when_true, when_false = narrowing(cx, value)
        onward, leaving = (when_true, when_false) if every else (when_false, when_true)
        held = {**outlasting(cx, held, value), **onward}
        left.append(leaving)
        narrow(cx, onward)
    cx.narrowed = saved
    return (held, common(left)) if every else (common(left), held)


def truth_narrowing(cx: FnCtxt, test: ast.expr) -> tuple[Narrowed, Narrowed]:
    found = optional_path(cx, test)
    if found is not None:
        return present_path(cx, test), absent_path(cx, test) if always_true(cx, found[1].inner) else {}
    rewrite = cx.truths.get(test)
    if rewrite is not None and rewrite.negate and rewrite.call in cx.instance_tests:
        is_false_member, otherwise = cx.instance_tests[rewrite.call]
        return otherwise, is_false_member
    return {}, {}


def always_true(cx: FnCtxt, t: Type) -> bool:
    return isinstance(t, ClassT | DynT) and no_truth_method(cx, t)


def union_truth(cx: FnCtxt, test: ast.expr, t: Type) -> bool:
    if not names_path(test) or not isinstance(t, UnionT):
        return False
    falsy = [m for m in t.members if is_false(m)]
    if len(falsy) != 1 or not all(always_true(cx, m) for m in t.members if not is_false(m)):
        return False
    call = called("isinstance", [test, loaded("bool", test)], test)
    cx.enter.expr(cx, call, BOOL, Mode.READ)
    cx.truths[test] = Rewrite(call, negate=True)
    return True


def optional_path(cx: FnCtxt, e: ast.expr) -> tuple[str, OptT] | None:
    key, t = path_key(cx, e), cx.types.get(e)
    return None if key is None or key in cx.narrowed or not isinstance(t, OptT) else (key, t)


def told_before(cx: FnCtxt, told: tuple[Narrowed, Narrowed], later: ast.expr) -> tuple[Narrowed, Narrowed]:
    return outlasting(cx, told[0], later), outlasting(cx, told[1], later)


def equal_narrowing(cx: FnCtxt, test: ast.expr) -> tuple[Narrowed, Narrowed]:
    if not compares_once(test, ast.Eq | ast.NotEq):
        return {}, {}
    left, right = compared_pair(test)
    told = present_when_equal(cx, left, right) or literal_narrowing(cx, left, [right])
    same, other = told_before(cx, told, right)
    return (same, other) if isinstance(test.ops[0], ast.Eq) else (other, same)


def member_narrowing(cx: FnCtxt, test: ast.expr) -> tuple[Narrowed, Narrowed] | None:
    if not compares_once(test, ast.In | ast.NotIn):
        return None
    held = test.comparators[0]
    if isinstance(held, DISPLAYS):
        told = literal_narrowing(cx, test.left, held.elts)
        if any(told):
            return told if isinstance(test.ops[0], ast.In) else (told[1], told[0])
    found = {} if may_hold_none(cx, held) else present_path(cx, test.left)
    other = present_path(cx, test.left) if isinstance(held, DISPLAYS) and any(map(is_none, held.elts)) else {}
    inside, apart = told_before(cx, (found, other), held)
    return (inside, apart) if isinstance(test.ops[0], ast.In) else (apart, inside)


def may_hold_none(cx: FnCtxt, held: ast.expr) -> bool:
    if isinstance(held, DISPLAYS):
        return not all(isinstance(item, ast.Constant) and not is_none(item) for item in held.elts)
    t = cx.types.get(held)
    kinds = [t.key] if isinstance(t, DictT) else [t.elem] if isinstance(t, ListT | SetT | VarTupleT) else [NONE]
    return any(isinstance(kind, OptT) or kind in (NONE, JSONV) for kind in kinds)


def present_when_equal(cx: FnCtxt, left: ast.expr, right: ast.expr) -> tuple[Narrowed, Narrowed] | None:
    path = optional_path(cx, left)
    if path is None or cx.types.get(right) != path[1].inner or not immutable(path[1].inner):
        return None
    return present_path(cx, left), {}


def literal_narrowing(cx: FnCtxt, left: ast.expr, given: list[ast.expr]) -> tuple[Narrowed, Narrowed]:
    t, key = cx.types.get(left), path_key(cx, left)
    values = [v.value for v in given if isinstance(v, ast.Constant) and isinstance(v.value, int | str)]
    if key is None or t is None or not values or len(values) < len(given):
        return {}, {}
    known = t if isinstance(t, LitT) else told_values(cx, left)
    if known is None:
        return first_told(cx, left, t, values), {}
    if any(v not in known.values for v in values):
        return {}, {}
    held, rest = [tuple(v for v in known.values if (v in values) is same) for same in (True, False)]
    key = key if known is t else f"{key}{ONE_OF}"
    return {key: LitT(known.name, held)}, {key: LitT(known.name, rest)} if rest else {}


def first_told(cx: FnCtxt, left: ast.expr, t: Type, values: list[int | str]) -> Narrowed:
    kind = {STR: str, INT: int}.get(t)
    if not isinstance(t, Prim) or isinstance(t, RefinedT) or not isinstance(left, ast.Name) or kind is None:
        return {}
    if any(type(v) is not kind for v in values):
        return {}
    key = cx.bindings.key(left)
    return {} if changed_elsewhere(cx, key) else {f"{key}{ONE_OF}": LitT(t.name, tuple(dict.fromkeys(values)))}


def none_narrowing(cx: FnCtxt, test: ast.expr) -> tuple[Narrowed, Narrowed]:
    typed = typed_narrowing(cx, test)
    if typed is not None:
        return typed
    if not compares_once(test, ast.Is | ast.IsNot) or not is_none(test.comparators[0]):
        return {}, {}
    found, missing = present_path(cx, test.left), absent_path(cx, test.left)
    return (found, missing) if isinstance(test.ops[0], ast.IsNot) else (missing, found)


def present_path(cx: FnCtxt, e: ast.expr) -> Narrowed:
    key, t = optional_path(cx, e) or ("", None)
    left = [] if t is None else [m for m in possible(cx.narrowed, key, t) if m != NONE]
    return {} if t is None else {key: t.inner, **(narrowed_to(key, left) if left else {})}


def absent_path(cx: FnCtxt, e: ast.expr) -> Narrowed:
    key, t = optional_path(cx, e) or ("", None)
    return {} if t is None or t.inner == JSONV else narrowed_to(key, [NONE])


def unnarrowed(cx: FnCtxt, e: ast.expr) -> Type:
    saved = dict(cx.narrowed)
    key = path_key(cx, e)
    if key is not None and not isinstance(e, ast.NamedExpr):
        cx.narrowed.pop(key, None)
    t = cx.enter.expr(cx, e, None, Mode.READ)
    cx.narrowed = saved
    kill_assigned(cx, [e])
    return t


def each_branch(cx: FnCtxt, e: ast.IfExp, visit: Callable[[ast.expr], R]) -> list[R]:
    cx.enter.condition(cx, e.test)
    found = []
    for branch, names in zip((e.body, e.orelse), narrowing(cx, e.test), strict=True):
        saved = dict(cx.narrowed)
        narrow(cx, names)
        found.append(visit(branch))
        cx.narrowed = saved
    return found


def each_leaf(cx: FnCtxt, e: ast.expr, visit: Callable[[ast.expr], R]) -> list[R]:
    if not isinstance(e, ast.IfExp):
        return [visit(e)]
    return [found for part in each_branch(cx, e, lambda branch: each_leaf(cx, branch, visit)) for found in part]
