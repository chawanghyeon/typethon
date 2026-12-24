import ast
from collections.abc import Container
from functools import reduce

from typethon.diagnostics.errors import CompileError
from typethon.middle.types import BOOL, JSONV, EitherT, OptT, Type, UnionT
from typethon.syntax.expressions import leaves
from typethon.syntax.flow import endless
from typethon.syntax.names import names_within, without_names
from typethon.syntax.statements import assigned_target
from typethon.typeck.conditions import ASSIGNED, common, either, narrowing
from typethon.typeck.inferred_params import learn_inner, learn_later_calls
from typethon.typeck.narrowing import kill_assigned, narrow, path_key, same_value, stable_keys, verify_stable
from typethon.typeck.never_returns import recover
from typethon.typeck.state import FnCtxt, LoopExits, Narrowed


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


def block(cx: FnCtxt, body: list[ast.stmt]) -> Narrowed | None:
    saved = dict(cx.narrowed)
    cx.killed.append(set())
    for s in body:
        attempt(cx, s)
    end = None if leaves_always(body, cx.never) else dict(cx.narrowed)
    killed = cx.killed.pop()
    if cx.killed:
        cx.killed[-1] |= killed
    cx.narrowed = without_names(saved, killed)
    return end


def attempt(cx: FnCtxt, s: ast.stmt) -> None:
    before = (dict(cx.narrowed), cx.loops, cx.handling)
    depths = [(held, len(held)) for held in (cx.killed, cx.exits, cx.key_loops)]
    try:
        cx.enter.stmt(cx, s)
        if isinstance(s, ast.Assert):
            narrow(cx, narrowing(cx, s.test)[0])
    except CompileError as e:
        recover(cx, e)
        learn_later_calls(cx, s)
        learn_inner(cx, s)
        cx.narrowed, cx.loops, cx.handling = before
        for held, depth in depths:
            del held[depth:]
        kill_assigned(cx, [s], lent=True)
        poison(cx, s)


def poison(cx: FnCtxt, s: ast.AST) -> None:
    names = names_within(s)
    tests = [n for t in tested(s) for n in names_within(t)]
    stored = {cx.bindings.key(n) for n in names if isinstance(n.ctx, ast.Store)}
    filled = {cx.bindings.key(n) for n in names} & set(cx.partial) - set(cx.early)
    known = {name for name, var in cx.current().vars.items() if var.type != BOOL}
    narrowed = {cx.bindings.key(n) for n in tests} & known
    cx.poisoned |= stored | filled | narrowed
    for key in filled:
        del cx.partial[key]


def narrow_stored(cx: FnCtxt, s: ast.Assign | ast.AnnAssign) -> None:
    target, value = assigned_target(s), s.value
    key, declared = (None, None) if target is None else (path_key(cx, target), cx.types.get(target))
    if key is None or declared is None or value is None:
        return
    if declared == JSONV:
        narrow(cx, same_value(cx, key, value))
        return
    got = reduce(either, map(cx.types.get, leaves(value)))
    if got is not None and (got in members(declared) or isinstance(declared, EitherT)):
        narrow(cx, {key: got, f"{key}{ASSIGNED}": got})


def narrowed_block(cx: FnCtxt, body: list[ast.stmt], names: Narrowed) -> Narrowed | None:
    saved = dict(cx.narrowed)
    narrow(cx, names)
    end = block(cx, body)
    cx.narrowed = {k: v for k, v in saved.items() if k in cx.narrowed or k in names}
    return end


def after_loop(cx: FnCtxt, s: ast.While, end: Narrowed | None, exits: LoopExits) -> None:
    states = [*([] if end is None or endless(s) else [end]), *exits.breaks]
    if states:
        narrow(cx, common(states))
