import ast

from typethon.build_await import AwaitBuilder
from typethon.errors import span_of
from typethon.mir import Local, Operand, Place, Raise, RefKind, Unreachable
from typethon.types import EXCEPTION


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
        self.emit_call(Raise(error, chain), given, None, None, span_of(s))
        self.end_statement(s)
        self.terminate(Unreachable())
        self.current = self.new_block()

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
