import ast
from abc import ABC, abstractmethod
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import ForLoop, Intrinsic, LoopKind
from typethon.middle.types import BOOL, INT, Kind, SetT
from typethon.mir.body import (
    Assign,
    BinaryOp,
    BlockId,
    Constant,
    Copy,
    Goto,
    Local,
    Operand,
    Place,
    RefKind,
    SwitchInt,
    UnaryOp,
    Use,
)
from typethon.mir.build_loops import LoopBuilder, moved
from typethon.syntax.astutil import call_args


class Cursor(ABC):
    def __init__(self, b: LoopBuilder, where: Span) -> None:
        self.b = b
        self.where = where
        self.owned: list[Local] = []

    @abstractmethod
    def step(self) -> Local: ...

    @abstractmethod
    def bind(self, target: ast.Name) -> None: ...

    def counter(self) -> Local:
        local = self.b.temp(INT, "position")
        self.b.push(Assign(Place(local), Use(Constant(0, INT)), self.where))
        return local

    def track(self) -> None:
        self.at = self.counter()
        self.index = self.counter()

    def split(self, cond: Local, inside: int, outside: int) -> None:
        self.b.terminate(SwitchInt(Copy(Place(cond)), inside, outside, self.where))
        self.b.current = inside

    def bump(self, counter: Local, index: Local | None) -> None:
        if index is not None:
            self.b.push(Assign(Place(index), Use(Copy(Place(counter))), self.where))
        plus = BinaryOp("Add", Copy(Place(counter)), Constant(1, INT), self.where.line)
        self.b.push(Assign(Place(counter), plus, self.where))

    def below(self, counter: Local, limit: Operand) -> Local:
        got = self.b.temp(BOOL, "position")
        self.b.push(Assign(Place(got), BinaryOp("Lt", Copy(Place(counter)), limit, self.where.line), self.where))
        return got


class IndexedCursor(Cursor):
    def __init__(self, b: LoopBuilder, where: Span, items: Local) -> None:
        super().__init__(b, where)
        self.items = items
        self.track()

    def liveness(self) -> tuple[Intrinsic, Local] | None:
        if isinstance(self.b.locals[self.items].ty, SetT):
            return Intrinsic.SET_LIVE, self.items
        if self.items in self.b.gone:
            return Intrinsic.DICT_LIVE, self.b.gone[self.items]
        return None

    def within(self) -> Local:
        return self.below(self.at, self.b.length_of(self.items, self.where))

    def step(self) -> Local:
        live = self.liveness()
        if live is None:
            got = self.within()
            self.bump(self.at, self.index)
            return got
        top = self.b.current = self.b.jump_to_new([self.b.current])
        got = self.within()
        inside, done = self.b.new_block(), self.b.new_block()
        self.split(got, inside, done)
        self.bump(self.at, self.index)
        flag = self.b.temp(BOOL, "position")
        intrinsic, entries = live
        self.b.emit_call(intrinsic, [Copy(Place(entries)), Copy(Place(self.index))], Place(flag), None, self.where)
        self.split(flag, self.b.new_block(), top)
        self.b.terminate(Goto(done))
        self.b.current = done
        return got

    def bind(self, target: ast.Name) -> None:
        place = self.b.loop_slot(self.items, self.index, self.where.line)
        self.b.element_ref(self.b.variable(target), place, span_of(target))


class StrCursor(Cursor):
    def __init__(self, b: LoopBuilder, where: Span, text: Local) -> None:
        super().__init__(b, where)
        self.text = text
        self.offset = self.counter()

    def step(self) -> Local:
        return self.below(self.offset, self.b.length_of(self.text, self.where))

    def bind(self, target: ast.Name) -> None:
        self.b.next_char(self.b.var_place(target), self.text, self.offset, span_of(target))


class RangeCursor(Cursor):
    def __init__(self, b: LoopBuilder, where: Span, bounds: tuple[Operand, Operand, Operand]) -> None:
        super().__init__(b, where)
        self.start, stop, self.stride = bounds
        self.size = b.temp(INT, "range length")
        b.emit_call(Intrinsic.RANGE_LEN, [self.start, stop, self.stride], Place(self.size), None, where)
        self.track()

    def step(self) -> Local:
        got = self.below(self.at, Copy(Place(self.size)))
        self.bump(self.at, self.index)
        return got

    def bind(self, target: ast.Name) -> None:
        args = [self.start, self.stride, Copy(Place(self.index))]
        self.b.emit_call(Intrinsic.RANGE_AT, args, self.b.var_place(target), None, span_of(target))


class IteratorCursor(Cursor):
    def __init__(self, b: LoopBuilder, where: Span, source: ast.expr) -> None:
        super().__init__(b, where)
        self.source = source
        outer, b.scope = b.scope, []
        self.ref, held = b.iterator_ref(source, Kind.ITER)
        self.owned = [*b.scope, *([] if held is None else [held])]
        b.scope = outer
        self.item = self.ref

    def step(self) -> Local:
        self.item, more = self.b.advance(self.ref, self.source, self.where)
        self.owned.append(self.item)
        return more

    def bind(self, target: ast.Name) -> None:
        t = self.b.prog.types[target]
        self.b.overwrite(self.b.var_place(target), moved(Place(self.item), t), t, span_of(target))


def plural(i: int) -> str:
    return " " if i == 1 else "s 1-"


class CursorBuilder(LoopBuilder):
    def stmt_For(self, s: ast.For) -> None:
        how = self.prog.for_loops[s].kind
        if how is LoopKind.ZIP:
            self.zip_loop(s, self.prog.for_loops[s])
        elif how is LoopKind.ENUMERATE:
            self.enumerate_loop(s, self.prog.for_loops[s])
        else:
            super().stmt_For(s)

    def cursor(self, s: ast.For, part: ForLoop, name: ast.Name) -> Cursor:
        where, ref = span_of(s), self.locals[self.variable(name)].ref
        if part.kind is LoopKind.RANGE:
            start, stop, step, _ = self.range_bounds(s, part.source)
            return RangeCursor(self, where, (start, stop, step))
        if part.kind is LoopKind.ITERATOR:
            return IteratorCursor(self, where, part.source)
        sources = self.loop_sources([(part.source, part.view, ref or RefKind.SHARED)])
        make = StrCursor if part.kind is LoopKind.STR else IndexedCursor
        cursor = make(self, where, sources.items[0])
        cursor.owned = sources.owned
        return cursor

    def targets(self, s: ast.For) -> list[ast.Name]:
        assert isinstance(s.target, ast.Tuple)
        return [n for n in s.target.elts if isinstance(n, ast.Name)]

    def zip_loop(self, s: ast.For, loop: ForLoop) -> None:
        names = self.targets(s)
        cursors = [self.cursor(s, p, n) for p, n in zip(loop.parts, names, strict=True)]
        self.cursor_loop(s, cursors, names, loop.strict, lambda: None)

    def enumerate_loop(self, s: ast.For, loop: ForLoop) -> None:
        assert isinstance(loop.source, ast.Call)
        counted, item = self.targets(s)
        args = call_args(loop.source)
        where = span_of(s.target)
        (part,) = loop.parts
        cursor = self.cursor(s, part, item)
        start = self.temp(INT, args[1] if len(args) == 2 else s.iter)
        self.push(Assign(Place(start), Use(self.value(args[1]) if len(args) == 2 else Constant(0, INT)), where))
        seen = self.temp(INT, s.iter)
        self.push(Assign(Place(seen), Use(Constant(0, INT)), where))

        def count() -> None:
            first = Place(self.variable(counted))
            self.arithmetic("Add", (Copy(Place(start)), Copy(Place(seen))), first, s.iter, where)
            self.push(Assign(Place(seen), BinaryOp("Add", Copy(Place(seen)), Constant(1, INT), s.lineno), where))

        self.cursor_loop(s, [cursor], [item], False, count)

    def cursor_loop(
        self, s: ast.For, cursors: list[Cursor], names: list[ast.Name], strict: bool, before: Callable[[], None]
    ) -> None:
        where = span_of(s)
        strict = strict and len(cursors) > 1
        self.end_statement(s)
        failed = self.temp(INT, s.iter) if strict else None
        if failed is not None:
            self.push(Assign(Place(failed), Use(Constant(len(cursors) - 1, INT)), where))
        header = self.current = self.jump_to_new([self.current])
        missed = [self.missed_at(cursor, k, failed, where) for k, cursor in enumerate(cursors[:-1])]
        more = cursors[-1].step()

        def enter() -> None:
            before()
            for cursor, name in zip(cursors, names, strict=True):
                cursor.bind(name)

        if failed is not None:
            self.finishing = partial(self.match_lengths, s, cursors, failed)
        self.missed = missed
        self.owning_loop(s, more, header, enter, lambda: [local for cursor in cursors for local in cursor.owned])

    def missed_at(self, cursor: Cursor, k: int, failed: Local | None, where: Span) -> BlockId:
        got = cursor.step()
        stepped, missed = self.new_block(), self.new_block()
        self.terminate(SwitchInt(Copy(Place(got)), stepped, missed, where))
        self.current = missed
        if failed is not None:
            self.push(Assign(Place(failed), Use(Constant(k, INT)), where))
        self.current = stepped
        return missed

    def match_lengths(self, s: ast.For, cursors: list[Cursor], failed: Local) -> None:
        where = span_of(s)
        for i in range(1, len(cursors)):
            different = BinaryOp("NotEq", Copy(Place(failed)), Constant(i, INT), s.lineno)
            message = f"zip() argument {i + 1} is shorter than argument{plural(i)}{i}"
            self.assert_holds(different, s.iter, message, where, "ValueError")
        first = self.temp(BOOL, s.iter)
        self.push(Assign(Place(first), BinaryOp("Eq", Copy(Place(failed)), Constant(0, INT), s.lineno), where))
        self.diamond(Copy(Place(first)), partial(self.expect_end, s, cursors), lambda: None, where)

    def expect_end(self, s: ast.For, cursors: list[Cursor]) -> None:
        for i, cursor in enumerate(cursors[1:], 1):
            got = cursor.step()
            message = f"zip() argument {i + 1} is longer than argument{plural(i)}{i}"
            self.assert_holds(UnaryOp("Not", Copy(Place(got))), s.iter, message, span_of(s), "ValueError")
