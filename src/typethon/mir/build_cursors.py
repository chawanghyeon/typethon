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
from typethon.mir.build_checks import guard_int
from typethon.mir.build_loops import (
    LoopHead,
    advance,
    element_ref,
    iterator_ref,
    length_of,
    loop_body,
    loop_slot,
    loop_sources,
    next_char,
    owning_loop,
    range_bounds,
    single_loop,
)
from typethon.mir.build_places import value_of, var_place, variable
from typethon.mir.build_scopes import end_statement
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.astutil import call_args


class Cursor(ABC):
    def __init__(self, b: BodyBuilder, where: Span) -> None:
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
    def __init__(self, b: BodyBuilder, where: Span, items: Local) -> None:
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
        return self.below(self.at, length_of(self.b, self.items, self.where))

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
        place = loop_slot(self.b, self.items, self.index, self.where.line)
        element_ref(self.b, variable(self.b, target), place, span_of(target))


class StrCursor(Cursor):
    def __init__(self, b: BodyBuilder, where: Span, text: Local) -> None:
        super().__init__(b, where)
        self.text = text
        self.offset = self.counter()

    def step(self) -> Local:
        return self.below(self.offset, length_of(self.b, self.text, self.where))

    def bind(self, target: ast.Name) -> None:
        next_char(self.b, target, self.text, self.offset)


class RangeCursor(Cursor):
    def __init__(self, b: BodyBuilder, where: Span, bounds: tuple[Operand, Operand, Operand]) -> None:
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
        self.b.emit_call(Intrinsic.RANGE_AT, args, var_place(self.b, target), None, span_of(target))


class IteratorCursor(Cursor):
    def __init__(self, b: BodyBuilder, where: Span, source: ast.expr) -> None:
        super().__init__(b, where)
        self.source = source
        outer, b.scope = b.scope, []
        self.ref, held = iterator_ref(b, source, Kind.ITER)
        self.owned = [*b.scope, *([] if held is None else [held])]
        b.scope = outer
        self.item = self.ref

    def step(self) -> Local:
        self.item, more = advance(self.b, self.ref, self.source, self.where)
        self.owned.append(self.item)
        return more

    def bind(self, target: ast.Name) -> None:
        t = self.b.prog.types[target]
        self.b.overwrite(var_place(self.b, target), moved(Place(self.item), t), t, span_of(target))


def plural(i: int) -> str:
    return " " if i == 1 else "s 1-"


def stmt_For(b: BodyBuilder, s: ast.For) -> None:
    how = b.prog.for_loops[s].kind
    if how is LoopKind.ZIP:
        zip_loop(b, s, b.prog.for_loops[s])
    elif how is LoopKind.ENUMERATE:
        enumerate_loop(b, s, b.prog.for_loops[s])
    else:
        single_loop(b, s)


def cursor_over(b: BodyBuilder, s: ast.For, part: ForLoop, name: ast.Name) -> Cursor:
    where, ref = span_of(s), b.locals[variable(b, name)].ref
    if part.kind is LoopKind.RANGE:
        start, stop, step, _ = range_bounds(b, s, part.source)
        return RangeCursor(b, where, (start, stop, step))
    if part.kind is LoopKind.ITERATOR:
        return IteratorCursor(b, where, part.source)
    sources = loop_sources(b, [(part.source, part.view, ref or RefKind.SHARED)])
    make = StrCursor if part.kind is LoopKind.STR else IndexedCursor
    cursor = make(b, where, sources.items[0])
    cursor.owned = sources.owned
    return cursor


def loop_targets(s: ast.For) -> list[ast.Name]:
    assert isinstance(s.target, ast.Tuple)
    return [n for n in s.target.elts if isinstance(n, ast.Name)]


def zip_loop(b: BodyBuilder, s: ast.For, loop: ForLoop) -> None:
    bound = [(cursor_over(b, s, p, n), n) for p, n in zip(loop.parts, loop_targets(s), strict=True)]
    cursor_loop(b, s, bound, loop.strict, lambda: None)


def enumerate_loop(b: BodyBuilder, s: ast.For, loop: ForLoop) -> None:
    assert isinstance(loop.source, ast.Call)
    counted, *items = loop_targets(s)
    args = call_args(loop.source)
    where = span_of(s.target)
    cursors = [(cursor_over(b, s, part, item), item) for part, item in zip(loop.parts, items, strict=True)]
    start = b.temp(INT, args[1] if len(args) == 2 else s.iter)
    b.push(Assign(Place(start), Use(value_of(b, args[1]) if len(args) == 2 else Constant(0, INT)), where))
    seen = b.temp(INT, s.iter)
    b.push(Assign(Place(seen), Use(Constant(0, INT)), where))

    def count() -> None:
        first = Place(variable(b, counted))
        operands = (Copy(Place(start)), Copy(Place(seen)))
        guard_int(b, "Add", operands, s.iter, where)
        b.push(Assign(first, BinaryOp("Add", *operands, where.line), where))
        b.push(Assign(Place(seen), BinaryOp("Add", Copy(Place(seen)), Constant(1, INT), s.lineno), where))

    cursor_loop(b, s, cursors, loop.strict, count)


def cursor_loop(
    b: BodyBuilder, s: ast.For, bound: list[tuple[Cursor, ast.Name]], strict: bool, before: Callable[[], None]
) -> None:
    where, cursors = span_of(s), [cursor for cursor, _ in bound]
    strict = strict and len(cursors) > 1
    end_statement(b, s)
    failed = b.temp(INT, s.iter) if strict else None
    if failed is not None:
        b.push(Assign(Place(failed), Use(Constant(len(cursors) - 1, INT)), where))
    header = b.current = b.jump_to_new([b.current])
    missed = tuple(missed_at(b, cursor, k, failed, where) for k, cursor in enumerate(cursors[:-1]))
    more = cursors[-1].step()

    def enter() -> None:
        before()
        for cursor, name in bound:
            cursor.bind(name)

    finish = None if failed is None else partial(match_lengths, b, s, cursors, failed)
    head = LoopHead(Copy(Place(more)), header, None, missed, finish)
    run = partial(loop_body, b, s, head, enter)
    owning_loop(b, s, run, lambda: [local for cursor in cursors for local in cursor.owned])


def missed_at(b: BodyBuilder, cursor: Cursor, k: int, failed: Local | None, where: Span) -> BlockId:
    got = cursor.step()
    stepped, missed = b.new_block(), b.new_block()
    b.terminate(SwitchInt(Copy(Place(got)), stepped, missed, where))
    b.current = missed
    if failed is not None:
        b.push(Assign(Place(failed), Use(Constant(k, INT)), where))
    b.current = stepped
    return missed


def match_lengths(b: BodyBuilder, s: ast.For, cursors: list[Cursor], failed: Local) -> None:
    where = span_of(s)
    for i in range(1, len(cursors)):
        different = BinaryOp("NotEq", Copy(Place(failed)), Constant(i, INT), s.lineno)
        message = f"zip() argument {i + 1} is shorter than argument{plural(i)}{i}"
        b.assert_holds(different, s.iter, message, where, "ValueError")
    first = b.temp(BOOL, s.iter)
    b.push(Assign(Place(first), BinaryOp("Eq", Copy(Place(failed)), Constant(0, INT), s.lineno), where))
    b.diamond(Copy(Place(first)), partial(expect_end, b, s, cursors), lambda: None, where)


def expect_end(b: BodyBuilder, s: ast.For, cursors: list[Cursor]) -> None:
    for i, cursor in enumerate(cursors[1:], 1):
        got = cursor.step()
        message = f"zip() argument {i + 1} is longer than argument{plural(i)}{i}"
        b.assert_holds(UnaryOp("Not", Copy(Place(got))), s.iter, message, span_of(s), "ValueError")
