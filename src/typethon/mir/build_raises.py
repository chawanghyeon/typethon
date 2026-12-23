import ast
from contextlib import nullcontext
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import Intrinsic
from typethon.middle.special import runs_user_code
from typethon.middle.types import CATCH_ALL, EXCEPTION, ClassT, DynT, Kind, ancestors
from typethon.mir.body import (
    Assign,
    BasicBlock,
    BlockId,
    Call,
    Catch,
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
from typethon.mir.build_await import AwaitBuilder

EXCEPTION_ATTRIBUTES = {
    "args": Intrinsic.EXC_ARGS,
    "__notes__": Intrinsic.EXC_NOTES,
    "__cause__": Intrinsic.EXC_CAUSE,
    "__context__": Intrinsic.EXC_CONTEXT,
    "__suppress_context__": Intrinsic.EXC_SUPPRESSED,
    "errno": Intrinsic.EXC_ERRNO,
    "strerror": Intrinsic.EXC_STRERROR,
    "filename": Intrinsic.EXC_FILENAME,
    "code": Intrinsic.EXC_CODE,
}


class RaiseBuilder(AwaitBuilder):
    def stmt_Raise(self, s: ast.Raise) -> None:
        named = None if s.exc is None else self.local_named(s.exc)
        error: str | None = None
        if s.exc is None or named in self.holding:
            source = self.handling[-1] if named not in self.holding else self.holding[named]
            given = [self.exception_ref(source, s.exc or s)]
        elif s in self.prog.thrown:
            error, given = self.prog.thrown[s], [self.operand(s.exc)]
        elif self.prog.types.get(s.exc) == EXCEPTION:
            given = [self.operand(s.exc)]
        else:
            error, arg = self.prog.raises[s]
            given = [] if arg is None else [self.operand(arg)]
        chain = self.chain_kind(s)
        if chain == "from":
            given.append(self.cause_operand(s))
        target = self.new_block()
        unwind = self.raise_landing(error if s.exc is not None and named not in self.holding else None)
        self.terminate(Call(Raise(error, chain), tuple(given), None, target, self.next_call(), span_of(s), unwind))
        self.current = target
        self.end_statement(s)
        self.dead_end()

    def raise_landing(self, error: str | None) -> BlockId:
        line, depth = {CATCH_ALL, *ancestors(error or "", self.prog.exceptions)}, len(self.landings)
        while error is not None and depth and self.landings[depth - 1] in self.caught_by:
            if any(line & set(self.prog.catches[h]) for h in self.caught_by[self.landings[depth - 1]]):
                break
            depth -= 1
        with self.landing_at(depth):
            return self.cleanup()

    def handled(self, handler: ast.ExceptHandler) -> Local:
        held = self.temp(EXCEPTION, handler.name or "the exception being handled", None, Kind.CAUGHT)
        if handler.name is None or self.prog.bindings.rebinds(handler):
            return held
        key = self.prog.bindings.handlers[handler]
        if self.func.vars[key].type == EXCEPTION:
            self.vars[key] = held
        return held

    def stmt_Try(self, s: ast.Try) -> None:
        landing, first = self.new_block(), len(self.locals)
        self.caught_by[landing] = s.handlers
        inside = self.leaving_with(partial(self.block, s.orelse)) if s in self.prog.scopes else nullcontext()
        with inside:
            self.landings.append(landing)
            self.current = self.jump_to_new([self.current])
            self.block(s.body)
            self.landings.pop()
        made = [t for t in range(first, len(self.locals)) if self.locals[t].owns_heap]
        returned = [0] if self.locals[0].owns_heap and not self.returning else []
        owned: list[Statement] = [Drop(Place(t), span_of(s)) for t in [*returned, *self.released(made)]]
        self.current = self.jump_to_new([self.current])
        self.block(s.orelse)
        ends, test = [self.current], self.new_block()
        self.blocks[landing] = BasicBlock(owned, Goto(test))
        for k, handler in enumerate(s.handlers):
            self.current, body = test, self.new_block()
            test = self.new_block() if k + 1 < len(s.handlers) else self.cleanup()
            held = self.handled(handler)
            self.push(Drop(Place(held), span_of(handler)))
            catch = Catch(self.prog.catches[handler])
            self.terminate(Call(catch, (), Place(held), body, self.next_call(), span_of(handler), test))
            self.current = body
            with self.leaving_with(partial(self.leave_handler, handler, held)):
                self.handling.append(held)
                self.handler_body(handler)
                self.handling.pop()
            self.push(Drop(Place(held), span_of(handler)))
            ends.append(self.current)
        self.current = self.jump_to_new(ends)

    def hidden_by(self, handler: ast.ExceptHandler) -> Local | None:
        local = self.vars.get(self.prog.bindings.hidden.get(handler, ""))
        return None if local is None or self.locals[local].kind is Kind.CAUGHT else local

    def leave_handler(self, handler: ast.ExceptHandler, held: Local) -> None:
        local = self.hidden_by(handler)
        if local is not None:
            self.delete(local, span_of(handler))
        self.emit_call(Intrinsic.UNHANDLE, [self.exception_ref(held, handler)], None, None, span_of(handler))

    def handler_body(self, handler: ast.ExceptHandler) -> None:
        where = span_of(handler)
        if handler.name is not None:
            self.bind_caught(handler, self.vars[self.prog.bindings.handlers[handler]], where)
        local = self.hidden_by(handler)
        if local is None:
            self.block(handler.body)
            return
        outer, leaving = self.cleanup(), self.new_block()
        self.landings.append(leaving)
        self.block(handler.body)
        self.landings.pop()
        self.delete(local, where)
        end = self.current
        self.current = leaving
        self.delete(local, where)
        self.terminate(Goto(outer))
        self.current = end

    def bind_caught(self, handler: ast.ExceptHandler, local: Local, where: Span) -> None:
        t, held = self.locals[local].ty, self.handling[-1]
        if isinstance(t, ClassT):
            if runs_user_code(self.prog.funcs, self.prog.classes, DynT(t.name), ("__del__",)):
                self.locals[local].ref = RefKind.SHARED
            self.push(Assign(Place(local), Ref(Place(held, (Downcast(t),)), RefKind.SHARED), where))
            if not self.prog.bindings.rebinds(handler):
                self.holding[local] = held
        elif local != held:
            self.push(Drop(Place(local), where))
            self.emit_call(Intrinsic.EXC_HELD, [self.exception_ref(held, handler)], Place(local), None, where)

    def chain_kind(self, s: ast.Raise) -> str:
        if s.cause is None:
            return ""
        return "none" if self.prog.causes[s] is None else "from"

    def cause_operand(self, s: ast.Raise) -> Operand:
        cause = self.prog.causes[s]
        assert cause is not None
        held = self.holding_of(cause)
        if held is not None:
            return self.exception_ref(held, cause)
        return self.operand(cause)
