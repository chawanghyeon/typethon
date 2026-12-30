import ast
from collections.abc import Container
from contextlib import suppress
from functools import reduce

from typethon.diagnostics.errors import CompileError
from typethon.middle.program import Destructure, Func
from typethon.middle.types import (
    JSONV,
    NONE,
    DynT,
    EitherT,
    EnumT,
    Kind,
    ListT,
    LitT,
    OptT,
    TupleT,
    Type,
    UnionT,
    has_error,
)
from typethon.syntax.expressions import leaves
from typethon.syntax.flow import endless
from typethon.syntax.names import names_within
from typethon.syntax.statements import assigned_target, followed
from typethon.syntax.walk import nodes_in, walk
from typethon.typeck.annotations import resolve
from typethon.typeck.assignments import same_kind
from typethon.typeck.conditions import ASSIGNED, either, merged, narrowing
from typethon.typeck.inferred_params import learn_inner, learn_later_calls
from typethon.typeck.lineage import method_named
from typethon.typeck.narrowing import (
    doubt_stable,
    kill_assigned,
    narrow,
    outside,
    path_key,
    run_endings,
    same_value,
    stable_keys,
    verify_stable,
)
from typethon.typeck.never_returns import recover
from typethon.typeck.state import FnCtxt, LoopExits, Narrowed
from typethon.typeck.variables import declare

PARTED = (Destructure.UNPACK, Destructure.SPLIT, Destructure.ITEMS)


def check_loop(
    cx: FnCtxt, body: list[ast.stmt], names: Narrowed | None = None, assumed: Narrowed | None = None
) -> LoopExits:
    stable = stable_keys(cx, body)
    kill_assigned(cx, body, lent=True)
    cx.loops += 1
    cx.exits.append(LoopExits())
    end = narrowed_block(cx, body, names or {})
    exits = cx.exits.pop()
    cx.loops -= 1
    if stable and any(n in cx.failed for n in nodes_in(body)):
        doubt_stable(cx, body)
    verify_stable(cx, body, {**(assumed or {}), **stable}, [end, *exits.continues, *exits.breaks])
    narrow(cx, stable)
    return exits


def leaves_always(body: list[ast.stmt], never: Container[ast.expr]) -> bool:
    last = body[-1] if body else None
    if isinstance(last, ast.If):
        return leaves_always(last.body, never) and leaves_always(last.orelse, never)
    if isinstance(last, ast.Expr):
        return last.value in never
    return isinstance(last, ast.Return | ast.Break | ast.Continue | ast.Raise)


def members(t: Type) -> list[Type]:
    inner = t.inner if isinstance(t, OptT) else t
    parts = list(inner.members) if isinstance(inner, UnionT) else []
    return [*parts, *([inner] if isinstance(t, OptT) else [])]


def tested(s: ast.AST) -> list[ast.expr]:
    return [s.test] if isinstance(s, ast.If | ast.While | ast.Assert) else []


def told_apart(t: Type | None) -> bool:
    return t is None or t == JSONV or isinstance(t, OptT | UnionT | EitherT | DynT | LitT | EnumT)


def tested_keys(cx: FnCtxt, test: ast.expr) -> set[str]:
    nodes, found = list(walk(test)), set[str]()
    read = {n.value for n in nodes if isinstance(n, ast.Attribute | ast.Subscript)}
    for n in nodes:
        key = path_key(cx, n) if isinstance(n, ast.Name | ast.Attribute) else None
        var = None if key is None else cx.current().vars.get(key)
        t = cx.types.get(n) if var is None else var.type
        if key is not None and told_apart(t) and not (t == JSONV and n in read):
            found.add(key)
    return found


def decided(cx: FnCtxt, s: ast.If | ast.While) -> tuple[Narrowed, Narrowed]:
    try:
        cx.enter.condition(cx, s.test)
        return narrowing(cx, s.test)
    except CompileError as e:
        recover(cx, e)
    learn_later_calls(cx, s)
    poison(cx, s.test)
    cx.poisoned |= tested_keys(cx, s.test)
    return {}, {}


def block(cx: FnCtxt, body: list[ast.stmt]) -> Narrowed | None:
    saved = dict(cx.narrowed)
    cx.killed.append(set())
    for s in body:
        attempt(cx, s)
    end = None if leaves_always(body, cx.never) else dict(cx.narrowed)
    killed = cx.killed.pop()
    if cx.killed:
        cx.killed[-1] |= killed
    cx.narrowed = outside(cx, saved, killed)
    return end


def attempt(cx: FnCtxt, s: ast.stmt) -> None:
    if followed(s) in cx.failed:
        poison(cx, s)
        return
    cx.failed.discard(s)
    before = (dict(cx.narrowed), cx.loops, cx.handling)
    depths = [(held, len(held)) for held in (cx.killed, cx.exits, cx.endings, cx.key_loops)]
    try:
        cx.enter.stmt(cx, s)
        if isinstance(s, ast.Return):
            run_endings(cx, 0)
        if isinstance(s, ast.Assert):
            narrow(cx, narrowing(cx, s.test)[0])
    except CompileError as e:
        recover(cx, e)
        learn_later_calls(cx, s)
        cx.failed.add(s)
        given_again(cx, s)
        learn_inner(cx, s)
        cx.narrowed, cx.loops, cx.handling = before
        for held, depth in depths:
            del held[depth:]
        kill_assigned(cx, [s])
        poison(cx, s)


def callee_named(cx: FnCtxt, e: ast.expr) -> Func | None:
    if isinstance(e, ast.Name):
        return cx.funcs.get(e.id)
    owner = cx.types.get(e.value) if isinstance(e, ast.Attribute) else None
    return method_named(cx, owner, e.attr) if isinstance(e, ast.Attribute) and owner is not None else None


def result_type_of(cx: FnCtxt, value: ast.expr | None) -> Type | None:
    call = value.value if isinstance(value, ast.Await) else value
    if not isinstance(call, ast.Call):
        return None
    if isinstance(call.func, ast.Name) and call.func.id in cx.classes and call.func.id not in cx.generic_classes:
        return cx.libraries.object_type(call.func.id)
    callee = callee_named(cx, call.func)
    if callee is None or callee.patterns or callee.unsettled or callee.lends or callee.generator:
        return None
    return callee.returned if callee.coroutine == isinstance(value, ast.Await) else None


def known_type(cx: FnCtxt, s: ast.AST) -> Type | None:
    if isinstance(s, ast.AnnAssign):
        with suppress(CompileError):
            return resolve(cx, s.annotation) if s.value is not None and s.value not in cx.types else None
    return result_type_of(cx, s.value) if isinstance(s, ast.Assign) and s.value not in cx.types else None


def declared_anyway(cx: FnCtxt, s: ast.AST) -> set[str]:
    target = assigned_target(s) if isinstance(s, ast.Assign | ast.AnnAssign) else None
    t = known_type(cx, s) if isinstance(target, ast.Name) else None
    if not isinstance(target, ast.Name) or t is None or t == NONE or has_error(t):
        return set()
    key = cx.bindings.key(target)
    var = cx.current().vars.get(key)
    if var is None:
        declare(cx, cx.current(), target, Kind.LOCAL, t)
    return {key} if var is None or same_kind(t, var.type) else set()


def given_again(cx: FnCtxt, s: ast.AST) -> None:
    func = cx.current()
    stored = {cx.bindings.key(n) for n in names_within(s) if isinstance(n.ctx, ast.Store)}
    cx.retyped |= {(func.name, key) for key in stored & func.vars.keys() - declared_anyway(cx, s)}


def poison(cx: FnCtxt, s: ast.AST) -> None:
    names = names_within(s)
    stored = {cx.bindings.key(n) for n in names if isinstance(n.ctx, ast.Store)} - declared_anyway(cx, s)
    filled = {cx.bindings.key(n) for n in names} & set(cx.partial) - set(cx.early)
    cx.poisoned |= (stored | filled).union(*(tested_keys(cx, test) for test in tested(s)))
    for key in filled:
        del cx.partial[key]


def given_type(cx: FnCtxt, value: ast.expr) -> Type | None:
    return reduce(either, map(cx.types.get, leaves(value)))


def given_parts(cx: FnCtxt, value: ast.expr, count: int) -> list[Type | None]:
    if isinstance(value, ast.Tuple):
        return [given_type(cx, part) for part in value.elts]
    t = cx.types.get(value)
    return [*t.elems] if isinstance(t, TupleT) else [t.elem] * count if isinstance(t, ListT) else []


def given_names(cx: FnCtxt, s: ast.Assign | ast.AnnAssign) -> list[tuple[ast.Name, Type | None]]:
    target, value = assigned_target(s), s.value
    apart = isinstance(s, ast.Assign) and cx.destructures.get(s) in PARTED
    if not isinstance(target, ast.Tuple) or value is None or not apart:
        return []
    names = [e.id for e in target.elts if isinstance(e, ast.Name)]
    pairs = zip(target.elts, given_parts(cx, value, len(target.elts)), strict=False)
    return [(e, got) for e, got in pairs if isinstance(e, ast.Name) and names.count(e.id) == 1]


def narrow_to(cx: FnCtxt, key: str, declared: Type, got: Type | None) -> None:
    if got is not None and (got in members(declared) or isinstance(declared, EitherT)):
        narrow(cx, {key: got, f"{key}{ASSIGNED}": got})


def narrow_stored(cx: FnCtxt, s: ast.Assign | ast.AnnAssign) -> None:
    if isinstance(s, ast.Assign):
        narrow(cx, cx.exchanged.get(s, {}))
    for name, got in given_names(cx, s):
        whole, at = cx.wraps.get(name, cx.types.get(name)), path_key(cx, name)
        if at is not None and whole is not None and whole != JSONV:
            narrow_to(cx, at, whole, got)
    target, value = assigned_target(s), s.value
    key, declared = (None, None) if target is None else (path_key(cx, target), cx.types.get(target))
    if key is None or declared is None or value is None:
        return
    if declared == JSONV:
        narrow(cx, same_value(cx, key, value))
        return
    narrow_to(cx, key, declared, given_type(cx, value))


def narrowed_block(cx: FnCtxt, body: list[ast.stmt], names: Narrowed) -> Narrowed | None:
    saved = dict(cx.narrowed)
    narrow(cx, names)
    end = block(cx, body)
    cx.narrowed = {k: v for k, v in saved.items() if k in cx.narrowed}
    return end


def after_loop(cx: FnCtxt, s: ast.For | ast.While, end: Narrowed | None, exits: LoopExits) -> None:
    forever = isinstance(s, ast.While) and endless(s)
    states = [*([] if end is None or forever else [end]), *exits.breaks]
    if states:
        narrow(cx, merged(cx, states))
