import ast
from dataclasses import replace

from typethon.diagnostics.errors import span_of
from typethon.middle.program import Intrinsic
from typethon.middle.types import NONE, CoroT, TaskT
from typethon.mir.body import Await, Operand, Place, RefKind
from typethon.mir.build_displays import DisplayBuilder
from typethon.mir.build_loops import moved


def asyncio_name(e: ast.expr) -> str | None:
    f = e.func if isinstance(e, ast.Call) else None
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "asyncio":
        return f.attr
    return None


class AwaitBuilder(DisplayBuilder):
    cycles: set[str] | None = None

    def into_Await(self, e: ast.Await, dest: Place) -> None:
        self.awaiting(e, dest)

    def awaiting(self, e: ast.Await, dest: Place | None) -> None:
        t = self.prog.types[e]
        where = span_of(e)
        future, timeout = self.future(e.value)
        if t != NONE:
            dest = self.result_place(dest, t, e)
        else:
            dest = None
        self.enter_new_block()
        after = self.new_block()
        self.terminate(Await(future, timeout, dest, after, where, self.cleanup(), self.next_call()))
        self.current = after

    def future(self, e: ast.expr) -> tuple[Place, Place | None]:
        if asyncio_name(e) == "wait_for":
            return self.limited(e)
        return self.future_place(e), None

    def future_place(self, e: ast.expr) -> Place:
        t = self.prog.types[e]
        if isinstance(t, TaskT):
            tmp = self.temp(CoroT("asyncio.join", t.result), e)
            self.emit_call(Intrinsic.JOIN_OF, [self.borrowed_task(e, t)], Place(tmp), None, span_of(e))
            self.scope.append(tmp)
            return Place(tmp)
        assert isinstance(t, CoroT)
        if t.builtin or t.boxed or not self.recursive(t):
            tmp = self.temp(t, e)
        else:
            tmp = self.temp(replace(t, boxed=True), e)
        self.into(e, Place(tmp))
        self.scope.append(tmp)
        return Place(tmp)

    def borrowed_task(self, e: ast.expr, t: TaskT) -> Operand:
        if isinstance(e, ast.Name):
            return self.operand(e)
        return self.ref_to(self.temp_place(e), t, RefKind.SHARED, None, span_of(e))

    def recursive(self, t: CoroT) -> bool:
        if self.cycles is None:
            self.cycles = self.prog.coroutine_cycles()
        return t.func in self.cycles

    def limited(self, e: ast.expr) -> tuple[Place, Place]:
        coro, seconds = self.prog.arguments[e] if isinstance(e, ast.Call) else (e, e)
        future = self.future_place(coro)
        timer = self.temp(CoroT("asyncio.sleep", NONE), seconds)
        self.emit_call(Intrinsic.SLEEP_OF, [self.operand(seconds)], Place(timer), None, span_of(e))
        self.scope.append(timer)
        return future, Place(timer)

    def gather_into(self, e: ast.Call, dest: Place | None) -> None:
        assert dest is not None
        handles: list[Operand] = []
        for a in e.args:
            t = self.prog.types[a]
            assert isinstance(t, CoroT)
            handle = self.temp(TaskT(t.result), a)
            self.emit_call(Intrinsic.SPAWN, [self.value(a)], Place(handle), None, span_of(a))
            self.scope.append(handle)
            handles.append(moved(Place(handle), TaskT(t.result)))
        self.emit_call(Intrinsic.GATHER_OF, handles, dest, None, span_of(e))
