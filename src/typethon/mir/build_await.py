import ast
from dataclasses import replace

from typethon.diagnostics.errors import span_of
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import NONE, SLEEP, CoroT, TaskT
from typethon.mir.body import Await, Operand, Place, RefKind
from typethon.mir.build_places import into, operand_of, temp_place, value_of
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.expressions import is_place


def into_Await(b: BodyBuilder, e: ast.Await, dest: Place) -> None:
    future, timeout = future_of(b, e.value)
    result = None if b.prog.types[e] == NONE else dest
    b.enter_new_block()
    after = b.new_block()
    b.terminate(Await(future, timeout, result, after, span_of(e), b.cleanup(), b.next_call()))
    b.current = after


def future_of(b: BodyBuilder, e: ast.expr) -> tuple[Place, Place | None]:
    t = b.prog.types[e]
    if isinstance(t, CoroT) and t.func == "$future_wait_for":
        return limited(b, e)
    return future_place(b, e), None


def future_place(b: BodyBuilder, e: ast.expr) -> Place:
    t = b.prog.types[e]
    if isinstance(t, TaskT):
        tmp = b.temp(CoroT("$future_join", t.result, native="Ajoin"), e)
        b.emit_call(Intrinsic.JOIN_OF, [borrowed_task(b, e, t)], Place(tmp), None, span_of(e))
        b.scope.append(tmp)
        return Place(tmp)
    assert isinstance(t, CoroT)
    if t.builtin or t.boxed or not recursive(b, t):
        tmp = b.temp(t, e)
    else:
        tmp = b.temp(replace(t, boxed=True), e)
    into(b, e, Place(tmp))
    b.scope.append(tmp)
    return Place(tmp)


def borrowed_task(b: BodyBuilder, e: ast.expr, t: TaskT) -> Operand:
    if is_place(e):
        return operand_of(b, e)
    return b.ref_to(temp_place(b, e), t, RefKind.SHARED, None, span_of(e))


def recursive(b: BodyBuilder, t: CoroT) -> bool:
    if b.cycles is None:
        b.cycles = b.prog.coroutine_cycles()
    return t.func in b.cycles


def limited(b: BodyBuilder, e: ast.expr) -> tuple[Place, Place]:
    coro, seconds = b.prog.arguments[e] if isinstance(e, ast.Call) else (e, e)
    future = future_place(b, coro)
    timer = b.temp(SLEEP, seconds)
    b.emit_call(Intrinsic.SLEEP_OF, [operand_of(b, seconds)], Place(timer), None, span_of(e))
    b.scope.append(timer)
    return future, Place(timer)


def own_task(b: BodyBuilder, e: ast.expr, t: TaskT) -> Operand:
    handle = b.temp(t, e)
    if is_place(e):
        b.emit_call(Intrinsic.COPY, [operand_of(b, e)], Place(handle), None, span_of(e))
    else:
        into(b, e, Place(handle))
    b.scope.append(handle)
    return moved(Place(handle), t)


def gather_into(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    assert dest is not None
    handles: list[Operand] = []
    for a in e.args:
        t = b.prog.types[a]
        if isinstance(t, TaskT):
            handles.append(own_task(b, a, t))
            continue
        assert isinstance(t, CoroT)
        handle = b.temp(TaskT(t.result), a)
        b.emit_call(Intrinsic.PREPARE, [value_of(b, a)], Place(handle), None, span_of(a))
        b.scope.append(handle)
        handles.append(moved(Place(handle), TaskT(t.result)))
    b.emit_call(Intrinsic.GATHER_OF, handles, dest, None, span_of(e))
