import ast
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import ForLoop, LoopKind
from typethon.middle.types import BOOL, INT, IterT, Kind, SetT
from typethon.mir.body import (
    Assign,
    BinaryOp,
    BlockId,
    Constant,
    Copy,
    Delete,
    Goto,
    Local,
    Operand,
    Place,
    RefKind,
    SwitchInt,
    UnaryOp,
    Use,
)
from typethon.mir.build_checks import above_zero, guard_int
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
from typethon.mir.build_scopes import end_statement, released
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.calls import call_args


@dataclass(frozen=True)
class Cursor:
    step: Callable[[], Local]
    bind: Callable[[ast.Name], None]
    owned: list[Local]
    ended: Callable[[], None] = lambda: None


def counter(b: BodyBuilder, where: Span) -> Local:
    return starting(b, Constant(0, INT), where)


def split(b: BodyBuilder, cond: Local, inside: int, outside: int, where: Span) -> None:
    b.terminate(SwitchInt(Copy(Place(cond)), inside, outside, where))
    b.current = inside


def bump(b: BodyBuilder, count: Local, index: Local, where: Span) -> None:
    b.push(Assign(Place(index), Use(Copy(Place(count))), where))
    b.push(Assign(Place(count), BinaryOp("Add", Copy(Place(count)), Constant(1, INT), where.line), where))


def starting(b: BodyBuilder, first: Operand, where: Span) -> Local:
    local = b.temp(INT, "position")
    b.push(Assign(Place(local), Use(first), where))
    return local


def lower(b: BodyBuilder, count: Local, index: Local, where: Span) -> None:
    b.push(Assign(Place(count), BinaryOp("Sub", Copy(Place(count)), Constant(1, INT), where.line), where))
    b.push(Assign(Place(index), Use(Copy(Place(count))), where))


def still_inside(b: BodyBuilder, count: Local, size: Operand, where: Span) -> Local:
    got = above_zero(b, count, where)
    inside, done = b.new_block(), b.new_block()
    split(b, got, inside, done, where)
    b.push(Assign(Place(got), BinaryOp("LtE", Copy(Place(count)), size, where.line), where))
    b.terminate(Goto(done))
    b.current = done
    return got


def below(b: BodyBuilder, count: Local, limit: Operand, where: Span) -> Local:
    got = b.temp(BOOL, "position")
    b.push(Assign(Place(got), BinaryOp("Lt", Copy(Place(count)), limit, where.line), where))
    return got


def liveness(b: BodyBuilder, items: Local) -> tuple[Intrinsic, Local] | None:
    if isinstance(b.locals[items].ty, SetT):
        return Intrinsic.SET_LIVE, items
    return (Intrinsic.DICT_LIVE, b.gone[items]) if items in b.gone else None


def next_index(b: BodyBuilder, where: Span, items: Local, spots: tuple[Local, Local], backward: bool) -> Local:
    at, index = spots
    live, move = liveness(b, items), lower if backward else bump

    def left() -> Local:
        size = length_of(b, items, where)
        return still_inside(b, at, size, where) if backward else below(b, at, size, where)

    if live is None:
        got = left()
        move(b, at, index, where)
        return got
    top = b.current = b.jump_to_new([b.current])
    got = left()
    inside, done = b.new_block(), b.new_block()
    split(b, got, inside, done, where)
    move(b, at, index, where)
    flag = b.temp(BOOL, "position")
    intrinsic, entries = live
    b.emit_call(intrinsic, [Copy(Place(entries)), Copy(Place(index))], Place(flag), None, where)
    split(b, flag, b.new_block(), top, where)
    b.terminate(Goto(done))
    b.current = done
    return got


def indexed_cursor(b: BodyBuilder, where: Span, items: Local, owned: list[Local], backward: bool) -> Cursor:
    at = starting(b, length_of(b, items, where), where) if backward else counter(b, where)
    index = counter(b, where)

    def bind(target: ast.Name) -> None:
        place = loop_slot(b, items, index, where.line)
        element_ref(b, variable(b, target), place, span_of(target))

    return Cursor(lambda: next_index(b, where, items, (at, index), backward), bind, owned)


def text_cursor(b: BodyBuilder, where: Span, text: Local, owned: list[Local], backward: bool) -> Cursor:
    offset = counter(b, where)
    return Cursor(
        lambda: below(b, offset, length_of(b, text, where), where),
        lambda target: next_char(b, target, text, offset, backward),
        owned,
    )


def range_cursor(b: BodyBuilder, where: Span, bounds: tuple[Operand, Operand, Operand], backward: bool) -> Cursor:
    start, _, stride = bounds
    size = b.temp(INT, "range length")
    b.emit_call(Intrinsic.RANGE_LEN, list(bounds), Place(size), None, where)
    at = starting(b, Copy(Place(size)), where) if backward else counter(b, where)
    index = counter(b, where)

    def step() -> Local:
        got = above_zero(b, at, where) if backward else below(b, at, Copy(Place(size)), where)
        (lower if backward else bump)(b, at, index, where)
        return got

    def bind(target: ast.Name) -> None:
        args = [start, stride, Copy(Place(index))]
        b.emit_call(Intrinsic.RANGE_AT, args, var_place(b, target), None, span_of(target))

    return Cursor(step, bind, [])


def iterator_cursor(b: BodyBuilder, where: Span, source: ast.expr) -> Cursor:
    outer, b.scope = b.scope, []
    ref, held = iterator_ref(b, source, Kind.ITER)
    owned = [*b.scope, *([] if held is None else [held])]
    b.scope = outer

    def step() -> Local:
        item, more = advance(b, ref, source, where)
        owned.append(item)
        return more

    def bind(target: ast.Name) -> None:
        t = b.prog.types[target]
        b.overwrite(var_place(b, target), moved(Place(owned[-1]), t), t, span_of(target))

    return Cursor(step, bind, owned, lambda: b.push(Delete(Place(owned[-1]), where)))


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
        return range_cursor(b, where, (start, stop, step), part.backward)
    if part.kind is LoopKind.ITERATOR:
        return iterator_cursor(b, where, part.source)
    sources = loop_sources(b, [(part.source, part.view, ref or RefKind.SHARED)])
    make = text_cursor if part.kind is LoopKind.STR else indexed_cursor
    return make(b, where, sources.items[0], sources.owned, part.backward)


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


def last_first(cursors: list[Cursor]) -> list[Local]:
    return [local for cursor in reversed(cursors) for local in cursor.owned]


def sources_ended(b: BodyBuilder, s: ast.For, cursors: list[Cursor], failed: Local | None) -> None:
    cursors[-1].ended()
    if failed is not None:
        match_lengths(b, s, cursors, failed)
    if s.orelse:
        for local in released(b, [i for i in last_first(cursors) if isinstance(b.locals[i].ty, IterT)]):
            b.drop_owned(local, span_of(s))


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

    finish = partial(sources_ended, b, s, cursors, failed)
    head = LoopHead(Copy(Place(more)), header, None, missed, finish)
    run = partial(loop_body, b, s, head, enter)
    owning_loop(b, s, run, partial(last_first, cursors))


def missed_at(b: BodyBuilder, cursor: Cursor, k: int, failed: Local | None, where: Span) -> BlockId:
    got = cursor.step()
    stepped, missed = b.new_block(), b.new_block()
    b.terminate(SwitchInt(Copy(Place(got)), stepped, missed, where))
    b.current = missed
    cursor.ended()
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
        cursor.ended()
