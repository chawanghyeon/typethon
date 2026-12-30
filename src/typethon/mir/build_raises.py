import ast
from contextlib import AbstractContextManager, nullcontext
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.exceptions import ancestors
from typethon.middle.function_names import MATCH_SUBJECT
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DerivedFn
from typethon.middle.special import HAS_NOTES, NOTES, runs_user_code
from typethon.middle.types import CATCH_ALL, EXCEPTION, ClassT, DynT, Kind
from typethon.mir.body import (
    Assign,
    BasicBlock,
    BlockId,
    Call,
    Catch,
    Delete,
    Downcast,
    Drop,
    Goto,
    Local,
    Operand,
    Place,
    Raise,
    Ref,
    RefKind,
    Statement,
)
from typethon.mir.build_places import exception_ref, holding_of, local_named, operand_of
from typethon.mir.build_scopes import build_block, end_statement, released
from typethon.mir.build_state import BodyBuilder

EXCEPTION_ATTRIBUTES = {
    "args": Intrinsic.EXC_ARGS,
    NOTES: Intrinsic.EXC_NOTES,
    HAS_NOTES: Intrinsic.EXC_NOTED,
    "__cause__": Intrinsic.EXC_CAUSE,
    "__context__": Intrinsic.EXC_CONTEXT,
    "__suppress_context__": Intrinsic.EXC_SUPPRESSED,
    "errno": Intrinsic.EXC_ERRNO,
    "strerror": Intrinsic.EXC_STRERROR,
    "filename": Intrinsic.EXC_FILENAME,
    "start": Intrinsic.EXC_START,
    "end": Intrinsic.EXC_END,
    "reason": Intrinsic.EXC_REASON,
    "encoding": Intrinsic.EXC_ENCODING,
    "code": Intrinsic.EXC_CODE,
    "message": Intrinsic.EXC_MESSAGE,
    "exceptions": Intrinsic.EXC_PARTS,
}


def stmt_Raise(b: BodyBuilder, s: ast.Raise) -> None:
    named = None if s.exc is None else local_named(b, s.exc)
    error: str | None = None
    if s.exc is None or named in b.holding:
        source = b.handling[-1] if named not in b.holding else b.holding[named]
        given = [exception_ref(b, source, s.exc or s)]
    elif s in b.prog.thrown:
        error, given = b.prog.thrown[s], [operand_of(b, s.exc)]
    elif b.prog.types.get(s.exc) == EXCEPTION:
        given = [operand_of(b, s.exc)]
    else:
        error, arg = b.prog.raises[s]
        given = [] if arg is None else [operand_of(b, arg)]
    chain = chain_kind(b, s)
    if chain == "from":
        given.append(cause_operand(b, s))
    target = b.new_block()
    exact = s.exc is not None and named not in b.holding and not isinstance(b.prog.types.get(s.exc), DynT)
    unwind = raise_landing(b, error if exact else None)
    b.terminate(Call(Raise(error, chain, s.exc is None), tuple(given), None, target, b.next_call(), span_of(s), unwind))
    b.current = target
    end_statement(b, s)
    b.dead_end()


def raise_landing(b: BodyBuilder, error: str | None) -> BlockId:
    line, depth = {CATCH_ALL, *ancestors(error or "", b.prog.exceptions)}, len(b.landings)
    while error is not None and depth and b.landings[depth - 1] in b.caught_by:
        if any(h in b.prog.guards or line & set(b.prog.catches[h]) for h in b.caught_by[b.landings[depth - 1]]):
            break
        depth -= 1
    with b.landing_at(depth):
        return b.cleanup()


def caught_local(b: BodyBuilder, handler: ast.ExceptHandler) -> Local:
    held = b.temp(EXCEPTION, handler.name or "the exception being handled", None, Kind.CAUGHT)
    if handler.name is None or b.prog.bindings.rebinds(handler):
        return held
    key = b.prog.bindings.handlers[handler]
    if b.func.vars[key].type == EXCEPTION:
        b.vars[key] = held
    return held


def leaving_body(b: BodyBuilder, s: ast.Try) -> AbstractContextManager[None]:
    return b.leaving_with(partial(build_block, b, s.finalbody or s.orelse), b.prog.scopes[s])


def ended_by(b: BodyBuilder, local: Local, where: Span) -> list[Statement]:
    drop = Drop(Place(local), where)
    subject = (b.locals[local].name or "").startswith(MATCH_SUBJECT)
    return [drop, Delete(Place(local), where, True, True)] if subject else [drop]


def stmt_Try(b: BodyBuilder, s: ast.Try) -> None:
    landing, first, gathered = b.new_block(), len(b.locals), len(b.gathered)
    b.caught_by[landing] = s.handlers
    inside = leaving_body(b, s) if s in b.prog.scopes else nullcontext()
    with inside:
        b.landings.append(landing)
        b.current = b.jump_to_new([b.current])
        build_block(b, s.body)
        b.landings.pop()
    inner = dict.fromkeys([*b.gathered[gathered:], *range(first, len(b.locals))])
    made = [t for t in inner if b.locals[t].owns_heap and t not in b.behind]
    returned = [0] if b.locals[0].owns_heap and not b.returning else []
    owned = [step for t in [*returned, *released(b, made)] for step in ended_by(b, t, span_of(s))]
    b.current = b.jump_to_new([b.current])
    build_block(b, s.orelse)
    ends, test = [b.current], b.new_block()
    b.blocks[landing] = BasicBlock(owned, Goto(test))
    for k, handler in enumerate(s.handlers):
        b.current, body = test, b.new_block()
        test = b.new_block() if k + 1 < len(s.handlers) else b.cleanup()
        held = caught_local(b, handler)
        b.push(Drop(Place(held), span_of(handler)))
        catch, given = guarded_catch(b, handler)
        b.terminate(Call(catch, given, Place(held), body, b.next_call(), span_of(handler), test))
        b.current = body
        with b.leaving_with(partial(leave_handler, b, handler, held)):
            b.handling.append(held)
            handler_body(b, handler)
            b.handling.pop()
        b.push(Drop(Place(held), span_of(handler)))
        ends.append(b.current)
    b.current = b.jump_to_new(ends)


def guarded_catch(b: BodyBuilder, handler: ast.ExceptHandler) -> tuple[Catch, tuple[Operand, ...]]:
    errors, test = b.prog.catches[handler], b.prog.guards.get(handler)
    if test is None:
        return Catch(errors), ()
    guard = b.prog.calls[test]
    assert isinstance(guard, DerivedFn)
    return Catch(errors, guard), tuple(operand_of(b, a) for a in b.prog.arguments[test])


def hidden_by(b: BodyBuilder, handler: ast.ExceptHandler) -> Local | None:
    local = b.vars.get(b.prog.bindings.hidden.get(handler, ""))
    return None if local is None or b.locals[local].kind is Kind.CAUGHT else local


def leave_handler(b: BodyBuilder, handler: ast.ExceptHandler, held: Local) -> None:
    local = hidden_by(b, handler)
    if local is not None:
        b.delete(local, span_of(handler))
    b.emit_call(Intrinsic.UNHANDLE, [exception_ref(b, held, handler)], None, None, span_of(handler))


def handler_body(b: BodyBuilder, handler: ast.ExceptHandler) -> None:
    where = span_of(handler)
    if handler.name is not None:
        bind_caught(b, handler, b.vars[b.prog.bindings.handlers[handler]], where)
    local = hidden_by(b, handler)
    if local is None:
        build_block(b, handler.body)
        return
    outer, leaving = b.cleanup(), b.new_block()
    b.landings.append(leaving)
    build_block(b, handler.body)
    b.landings.pop()
    b.delete(local, where)
    end = b.current
    b.current = leaving
    b.delete(local, where)
    b.terminate(Goto(outer))
    b.current = end


def bind_caught(b: BodyBuilder, handler: ast.ExceptHandler, local: Local, where: Span) -> None:
    t, held = b.locals[local].ty, b.handling[-1]
    if isinstance(t, ClassT):
        if runs_user_code(b.prog.funcs, b.prog.classes, DynT(t.name), ("__del__",)):
            b.locals[local].ref = RefKind.SHARED
        b.push(Assign(Place(local), Ref(Place(held, (Downcast(t),)), RefKind.SHARED), where))
        if not b.prog.bindings.rebinds(handler):
            b.holding[local] = held
    elif local != held:
        b.push(Drop(Place(local), where))
        b.emit_call(Intrinsic.EXC_HELD, [exception_ref(b, held, handler)], Place(local), None, where)


def chain_kind(b: BodyBuilder, s: ast.Raise) -> str:
    if s.cause is None:
        return ""
    return "none" if b.prog.causes[s] is None else "from"


def cause_operand(b: BodyBuilder, s: ast.Raise) -> Operand:
    cause = b.prog.causes[s]
    assert cause is not None
    held = holding_of(b, cause)
    if held is not None:
        return exception_ref(b, held, cause)
    return operand_of(b, cause)
