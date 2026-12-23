import ast

from typethon.diagnostics.errors import span_of
from typethon.middle.types import CATCH_ALL, EXCEPTION, Kind, ancestors
from typethon.mir.body import (
    BlockId,
    Call,
    Local,
    Operand,
    Place,
    Raise,
    RefKind,
    Unreachable,
)
from typethon.mir.build_await import AwaitBuilder


class RaiseBuilder(AwaitBuilder):
    def stmt_Raise(self, s: ast.Raise) -> None:
        named = None if s.exc is None else self.local_named(s.exc)
        error: str | None = None
        if s.exc is None or named in self.holding:
            source = self.handling[-1] if named not in self.holding else self.holding[named]
            given = [self.exception_ref(source, s)]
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
        self.terminate(Unreachable())
        self.current = self.new_block()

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
        key = self.prog.bindings.handlers[handler] if handler.name is not None else None
        if key is not None and self.func.vars[key].type == EXCEPTION:
            self.vars[key] = held
        return held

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

    def exception_ref(self, source: Local, at: ast.AST) -> Operand:
        return self.ref_to(Place(source), EXCEPTION, RefKind.SHARED, None, span_of(at))

    def local_named(self, e: ast.expr) -> Local | None:
        return self.vars.get(self.prog.bindings.key(e)) if isinstance(e, ast.Name) else None

    def holding_of(self, e: ast.expr) -> Local | None:
        local = self.local_named(e)
        return None if local is None else self.holding.get(local)
