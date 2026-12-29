import ast
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TypeVar

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DictView, LoopKind
from typethon.middle.special import DELEGATES
from typethon.middle.types import (
    BOOL,
    INT,
    DictT,
    IterT,
    Kind,
    ListT,
    SetT,
    Type,
    dict_fields,
    immutable,
    is_copy,
    of_any_length,
)
from typethon.mir.body import (
    Assign,
    BinaryOp,
    BlockId,
    Constant,
    Copy,
    Delete,
    Deref,
    Drop,
    Field,
    Goto,
    Index,
    Local,
    Move,
    Operand,
    Place,
    Projection,
    Ref,
    RefKind,
    SwitchInt,
    Use,
)
from typethon.mir.build_checks import check_count, length_of_place, list_parts, numbered
from typethon.mir.build_places import (
    binds_late,
    condition,
    copy_out,
    ends_of,
    into,
    is_global,
    place_of,
    standing,
    value_of,
    var_place,
    variable,
)
from typethon.mir.build_scopes import build_block, end_statement, leave_scopes, released
from typethon.mir.build_state import BodyBuilder, Loop, moved
from typethon.syntax.calls import method_call
from typethon.syntax.flow import endless, never_empty

R = TypeVar("R")


@dataclass
class Sources:
    items: list[Local]
    heads: list[Local]
    owned: list[Local]


@dataclass(frozen=True)
class LoopHead:
    more: Operand
    block: BlockId
    step: tuple[Local, Operand] | None = None
    missed: tuple[BlockId, ...] = ()
    finish: Callable[[], None] | None = None
    first: BlockId | None = None


def stmt_While(b: BodyBuilder, s: ast.While) -> None:
    header = b.enter_new_block()
    if binds_late(s.test):
        (held, missed), scope = ends_of(b, s.test), b.scope
        b.current = b.jump_to_new(missed)
        end_statement(b, s)
        left, b.current, b.scope = b.current, b.jump_to_new(held), scope
        end_statement(b, s)
        loop_body(b, s, LoopHead(Constant(True, BOOL), header, missed=(left,)), lambda: None)
        return
    more = Constant(True, BOOL) if endless(s) else condition(b, s)
    loop_body(b, s, LoopHead(more, header), lambda: None)


def loop_body(b: BodyBuilder, s: ast.For | ast.While, head: LoopHead, enter: Callable[[], None]) -> None:
    tested = b.current
    loop = Loop()
    b.loops.append(loop)
    start = b.current = b.new_block()
    if b.prog.interruptible and s.lineno > 0:
        b.emit_call(Intrinsic.INTERRUPT, [], None, None, span_of(s))
    enter()
    build_block(b, s.body)
    b.loops.pop()
    b.current = b.jump_to_new([b.current, *loop.continues])
    if head.step is not None:
        counter, amount = head.step
        b.push(Assign(Place(counter), BinaryOp("Add", Copy(Place(counter)), amount, s.lineno), span_of(s)))
    b.terminate(Goto(head.block))
    exit_block = b.new_block()
    forever = head.more == Constant(True, BOOL)
    b.blocks[tested].terminator = Goto(start) if forever else SwitchInt(head.more, start, exit_block, span_of(s))
    b.jump(head.missed, exit_block)
    if head.first is not None:
        b.blocks[head.first].terminator = Goto(start)
    b.current = exit_block
    if head.finish is not None:
        head.finish()
    if s.orelse:
        build_block(b, s.orelse)
        b.current = b.jump_to_new([b.current])
    b.jump(loop.breaks, b.current)


def single_loop(b: BodyBuilder, s: ast.For) -> None:
    how = b.prog.for_loops[s].kind
    if how in (LoopKind.ROWS, LoopKind.ITEMS):
        tuple_loop(b, s, how)
    elif how is LoopKind.RANGE:
        range_loop(b, s)
    elif how is LoopKind.STR:
        str_loop(b, s)
    elif how is LoopKind.MEMBERS:
        member_loop(b, s)
    elif how is LoopKind.ITERATOR:
        iterator_loop(b, s)
    elif how is LoopKind.CONSUME:
        consume_loop(b, s)
    else:
        list_loop(b, s)


def loop_source(b: BodyBuilder, s: ast.For) -> ast.expr:
    return b.prog.for_loops[s].source


def one_less(b: BodyBuilder, s: ast.For, value: Operand) -> Local:
    index = b.temp(INT, s.iter)
    b.push(Assign(Place(index), BinaryOp("Sub", value, Constant(1, INT), s.lineno), span_of(s)))
    return index


def position(b: BodyBuilder, s: ast.For, counter: Local, length: Operand) -> Local:
    if not b.prog.for_loops[s].backward:
        return counter
    index = one_less(b, s, length)
    b.push(Assign(Place(index), BinaryOp("Sub", Copy(Place(index)), Copy(Place(counter)), s.lineno), span_of(s)))
    return index


def range_bounds(b: BodyBuilder, s: ast.For, it: ast.expr) -> tuple[Operand, Operand, Operand, int]:
    assert isinstance(it, ast.Call)
    ops = [value_of(b, a) for a in it.args]
    start: Operand = Constant(0, INT)
    step: Operand = Constant(1, INT)
    if len(ops) == 1:
        (stop,) = ops
    elif len(ops) == 2:
        start, stop = ops
    else:
        start, stop, step = ops
        nonzero = BinaryOp("NotEq", step, Constant(0, INT), s.lineno)
        b.assert_holds(nonzero, it, "range() arg 3 must not be zero", span_of(s), "ValueError")
    return start, stop, step, len(ops)


def range_loop(b: BodyBuilder, s: ast.For) -> None:
    assert isinstance(s.target, ast.Name)
    start, stop, step, given = range_bounds(b, s, loop_source(b, s))
    end_statement(b, s)
    if given == 3 or b.prog.for_loops[s].backward:
        stepped_range(b, s, start, stop, step)
        return
    counted_into(b, s, var_place(b, s.target), start, stop)


def member_loop(b: BodyBuilder, s: ast.For) -> None:
    it = loop_source(b, s)
    assert isinstance(it, ast.Name) and isinstance(s.target, ast.Name)
    size = Constant(len(b.prog.enums[it.id].members), INT)
    end_statement(b, s)
    counted_into(b, s, var_place(b, s.target), Constant(0, INT), size)


def counted_into(b: BodyBuilder, s: ast.For, target: Place, start: Operand, stop: Operand) -> None:
    def enter(counter: Local) -> None:
        b.push(Assign(target, Use(Copy(Place(counter))), span_of(s.target)))

    counted_loop(b, s, start, lambda: stop, enter)


def counted_loop(
    b: BodyBuilder, s: ast.For, start: Operand, bound: Callable[[], Operand], enter: Callable[[Local], None]
) -> None:
    counter = b.temp(INT, s.iter)
    b.push(Assign(Place(counter), Use(start), span_of(s)))
    first = b.current if never_empty(s.iter) else None
    header = b.current = b.new_block() if first is not None else b.jump_to_new([b.current])
    below = b.temp(BOOL, s.iter)
    b.push(Assign(Place(below), BinaryOp("Lt", Copy(Place(counter)), bound(), s.lineno), span_of(s)))
    step = None if b.prog.for_loops[s].kind is LoopKind.STR else (counter, Constant(1, INT))
    loop_body(b, s, LoopHead(Copy(Place(below)), header, step, first=first), lambda: enter(counter))


def entered_if(b: BodyBuilder, s: ast.For, flag: Local) -> BlockId:
    inside, outside = b.new_block(), b.new_block()
    b.terminate(SwitchInt(Copy(Place(flag)), inside, outside, span_of(s)))
    b.current = inside
    return outside


def backward_loop(b: BodyBuilder, s: ast.For, length: Callable[[], Operand], enter: Callable[[Local], None]) -> None:
    left, some, held = b.temp(INT, s.iter), b.temp(BOOL, s.iter), b.temp(BOOL, s.iter)
    b.push(Assign(Place(left), Use(length()), span_of(s)))
    header = b.enter_new_block()
    b.push(Assign(Place(some), BinaryOp("Gt", Copy(Place(left)), Constant(0, INT), s.lineno), span_of(s)))
    ended = entered_if(b, s, some)
    b.push(Assign(Place(held), BinaryOp("LtE", Copy(Place(left)), length(), s.lineno), span_of(s)))
    head = LoopHead(Copy(Place(held)), header, (left, Constant(-1, INT)), (ended,))
    loop_body(b, s, head, lambda: enter(left))


def stepped_range(b: BodyBuilder, s: ast.For, start: Operand, stop: Operand, step: Operand) -> None:
    assert isinstance(s.target, ast.Name)
    count = b.temp(INT, s.iter)
    b.emit_call(Intrinsic.RANGE_LEN, [start, stop, step], Place(count), None, span_of(s))
    target = var_place(b, s.target)

    def enter(k: Local) -> None:
        at = position(b, s, k, Copy(Place(count)))
        b.emit_call(Intrinsic.RANGE_AT, [start, step, Copy(Place(at))], target, None, span_of(s.target))

    counted_loop(b, s, Constant(0, INT), lambda: Copy(Place(count)), enter)


def element_ref(b: BodyBuilder, local: Local, element: Place, where: Span) -> None:
    kind = b.locals[local].ref
    if kind is None:
        b.overwrite(Place(local), Copy(element), b.locals[local].ty, where)
    else:
        b.push(Assign(Place(local), Ref(element, kind), where))


def item_at(b: BodyBuilder, s: ast.For, items: Local, counter: Local) -> Place:
    if isinstance(b.locals[items].ty, SetT):
        skip_unless(b, s, Intrinsic.SET_LIVE, items, counter)
        return loop_slot(b, items, counter, s.lineno)
    index = one_less(b, s, Copy(Place(counter))) if b.prog.for_loops[s].backward else counter
    if items in b.gone:
        skip_unless(b, s, Intrinsic.DICT_LIVE, b.gone[items], index)
    return loop_slot(b, items, index, s.lineno)


def loop_slot(b: BodyBuilder, items: Local, index: Local, line: int) -> Place:
    return Place(items, (*stored_items(b, items), Index(index, line, checked=False)))


def stored_items(b: BodyBuilder, items: Local) -> tuple[Projection, ...]:
    return (Deref(), Field("keys")) if isinstance(b.locals[items].ty, SetT) else (Deref(),)


def owning_loop(b: BodyBuilder, s: ast.For, run: Callable[[], None], owned: Callable[[], list[Local]]) -> None:
    def release() -> None:
        for local in released(b, owned()):
            b.drop_owned(local, span_of(s))

    with b.leaving_with(release):
        run()
    release()


def skip_unless(b: BodyBuilder, s: ast.For, live: Intrinsic, entries: Local, counter: Local) -> None:
    flag = b.temp(BOOL, s.iter)
    b.emit_call(live, [Copy(Place(entries)), Copy(Place(counter))], Place(flag), None, span_of(s))
    b.loops[-1].continues.append(entered_if(b, s, flag))


def next_char(b: BodyBuilder, target: ast.Name, text: Local, offset: Local, backward: bool = False) -> None:
    char, where = var_place(b, target), span_of(target)
    cursor = b.ref_to(Place(offset), INT, RefKind.MUT, None, where)
    if not is_copy(b.locals[char.local].ty):
        b.push(Drop(char, where))
    step = Intrinsic.STR_LAST if backward else Intrinsic.STR_NEXT
    b.emit_call(step, [Copy(Place(text)), cursor], char, None, where)


def list_loop(b: BodyBuilder, s: ast.For) -> None:
    loop, where = b.prog.for_loops[s], span_of(s.target)
    target = s.target
    assert isinstance(target, ast.Name)
    elem = variable(b, target)
    iterable = loop.source if loop.view is None else viewed_dict(b, loop.source)

    def enter(items: list[Local], counter: Local) -> None:
        element_ref(b, elem, item_at(b, s, items[0], counter), where)

    kind = b.locals[elem].ref or RefKind.SHARED
    sequence_loop(b, s, [(iterable, loop.view, kind)], enter)


def str_loop(b: BodyBuilder, s: ast.For) -> None:
    assert isinstance(s.target, ast.Name)
    target, backward = s.target, b.prog.for_loops[s].backward

    def enter(items: list[Local], offset: Local) -> None:
        next_char(b, target, items[0], offset, backward)

    sequence_loop(b, s, [(loop_source(b, s), None, RefKind.SHARED)], enter)


def iterator_ref(b: BodyBuilder, source: ast.expr, kind: Kind) -> tuple[Local, Local | None]:
    t = b.prog.types[source]
    held = None
    if isinstance(source, ast.Name):
        place = var_place(b, source)
    else:
        held = b.temp(t, source, kind=kind)
        into(b, source, Place(held))
        place = Place(held)
    ref = b.temp(t, source, RefKind.MUT, kind)
    b.push(Assign(Place(ref), Ref(place, RefKind.MUT), span_of(source)))
    return ref, held


def advance(
    b: BodyBuilder, ref: Local, origin: ast.expr, where: Span, step: Intrinsic = Intrinsic.NEXT
) -> tuple[Local, Local]:
    t = b.locals[ref].ty
    assert isinstance(t, IterT)
    item, more = b.temp(t.item, origin), b.temp(BOOL, origin)
    b.emit_call(step, [Copy(Place(ref))], Place(item), None, where)
    b.emit_call(Intrinsic.YIELDED, [Copy(Place(ref))], Place(more), None, where)
    return item, more


def loop_owned(b: BodyBuilder, s: ast.For, make: Callable[[], R]) -> tuple[R, list[Local]]:
    outer, b.scope = b.scope, []
    made = make()
    owned, b.scope = b.scope, outer
    end_statement(b, s)
    return made, owned


def hold_updated(b: BodyBuilder, s: ast.For) -> None:
    updated = s.orelse[0] if s.orelse else None
    if not isinstance(updated, ast.AugAssign) or not isinstance(updated.target, ast.Name):
        return
    target, local = updated.target, variable(b, updated.target)
    t = b.prog.types[target]
    if immutable(t) and (is_global(b, local) or b.locals[local].ref is not None):
        old = Place(b.temp(t, target))
        if is_copy(t):
            b.push(Assign(old, Use(Copy(place_of(b, target))), span_of(target)))
        else:
            copy_out(b, place_of(b, target), t, old, span_of(target))
        b.given[target] = old


def iterator_loop(b: BodyBuilder, s: ast.For) -> None:
    source = loop_source(b, s)
    delegates = DELEGATES in vars(s)
    if delegates:
        hold_updated(b, s)
    (ref, held), owned = loop_owned(b, s, lambda: iterator_ref(b, source, Kind.ITER))
    header = b.current = b.jump_to_new([b.current])
    b.delegated |= {s.body[0]} if delegates else set()
    item, more = advance(b, ref, source, span_of(s), Intrinsic.DELEGATED if delegates else Intrinsic.NEXT)
    targets = s.target.elts if isinstance(s.target, ast.Tuple) else [s.target]
    t = b.locals[item].ty

    def parts() -> list[Place]:
        if not isinstance(s.target, ast.Tuple):
            return [Place(item)]
        if of_any_length(t):
            return [Place(part) for part in list_parts(b, Place(item), t, targets, span_of(s.target))]
        return [Place(item, (Field(str(j)),)) for j in range(len(targets))]

    def enter() -> None:
        for target, part in zip(targets, parts(), strict=True):
            assert isinstance(target, ast.Name)
            b.overwrite(
                var_place(b, target),
                moved(part, b.prog.types[target]),
                b.prog.types[target],
                span_of(target),
            )
        if len(targets) > 1 and of_any_length(t):
            b.drop_owned(item, span_of(s.target))

    def finish() -> None:
        b.ended = ref
        b.push(Delete(Place(item), span_of(s)))

    head = LoopHead(Copy(Place(more)), header, finish=finish)
    kept = [item, *owned, *([held] if held is not None else [])]
    owning_loop(b, s, partial(loop_body, b, s, head, enter), lambda: kept)


def consume_loop(b: BodyBuilder, s: ast.For) -> None:
    assert isinstance(s.target, ast.Name)
    source, elem, where = loop_source(b, s), b.prog.types[s.target], span_of(s.target)
    t, var = b.prog.types[source], var_place(b, s.target)
    made, owned = loop_owned(b, s, lambda: value_of(b, source))
    assert isinstance(made, Move)
    held = made.place.local

    def change(how: Intrinsic, dest: Place | None) -> None:
        b.emit_call(how, [b.ref_to(Place(held), t, RefKind.MUT, None, where)], dest, None, where)

    change(Intrinsic.REVERSE, None)
    header = b.current = b.jump_to_new([b.current])
    more, item = b.temp(BOOL, source), b.temp(elem, source)
    remaining = length_of_place(b, Place(held), where)
    b.push(Assign(Place(more), BinaryOp("Gt", remaining, Constant(0, INT), s.lineno), where))

    def enter() -> None:
        change(Intrinsic.POP, Place(item))
        b.overwrite(var, moved(Place(item), elem), elem, where)

    head = LoopHead(Copy(Place(more)), header)
    owning_loop(b, s, partial(loop_body, b, s, head, enter), lambda: [item, *owned, held])


def loop_names(b: BodyBuilder, s: ast.For) -> list[Local]:
    assert isinstance(s.target, ast.Tuple)
    return [variable(b, n) for n in s.target.elts if isinstance(n, ast.Name)]


def part_of(b: BodyBuilder, row: Place, t: Type | None, k: int, where: Span) -> Place:
    return numbered(b, row, k, where) if of_any_length(t) else row.project(Field(str(k)))


def tuple_loop(b: BodyBuilder, s: ast.For, how: LoopKind) -> None:
    assert isinstance(s.target, ast.Tuple)
    names, targets = loop_names(b, s), s.target.elts
    kinds = [b.locals[n].ref for n in names]
    view, where = b.prog.for_loops[s].view, span_of(s.target)
    iterable = loop_source(b, s) if view is None else viewed_dict(b, loop_source(b, s))
    sources = tuple_sources(iterable, how, kinds, view)
    held = row_type(b.prog.types.get(iterable), view)

    def enter(items: list[Local], counter: Local) -> None:
        row = item_at(b, s, items[0], counter) if how is LoopKind.ROWS else None
        if row is not None and of_any_length(held):
            check_count(b, row, held, targets, where)
        for j, local in enumerate(names):
            element = item_at(b, s, items[j], counter) if row is None else part_of(b, row, held, j, where)
            element_ref(b, local, element, span_of(s.target))

    sequence_loop(b, s, sources, enter)


def viewed_dict(b: BodyBuilder, it: ast.expr) -> ast.expr:
    viewed = None if isinstance(b.prog.types.get(it), DictT) else method_call(it)
    return it if viewed is None else viewed[1].value


def row_type(t: Type | None, view: DictView | None) -> Type | None:
    if isinstance(t, DictT):
        return t.key if view is DictView.KEYS else t.value
    return t.elem if isinstance(t, ListT | SetT) else None


def tuple_sources(
    it: ast.expr, how: LoopKind, kinds: list[RefKind | None], view: DictView | None
) -> list[tuple[ast.expr, DictView | None, RefKind]]:
    if how is LoopKind.ITEMS:
        call = method_call(it)
        assert call is not None
        d = call[1].value
        return [(d, DictView.KEYS, RefKind.SHARED), (d, DictView.VALS, kinds[-1] or RefKind.SHARED)]
    return [(it, view, RefKind.MUT if RefKind.MUT in kinds else RefKind.SHARED)]


def length_of(b: BodyBuilder, items: Local, where: Span) -> Operand:
    return length_of_place(b, Place(items, stored_items(b, items)), where)


def sequence_loop(
    b: BodyBuilder,
    s: ast.For,
    sources: list[tuple[ast.expr, DictView | None, RefKind]],
    enter: Callable[[list[Local], Local], None],
) -> None:
    iterate(b, s, loop_sources(b, sources), enter)


def loop_sources(b: BodyBuilder, sources: list[tuple[ast.expr, DictView | None, RefKind]]) -> Sources:
    outer, b.scope = b.scope, []
    places = {iterable: standing(b, iterable) for iterable in dict.fromkeys(source[0] for source in sources)}
    owned, b.scope = b.scope, outer
    items: list[Local] = []
    heads: dict[ast.expr, Local] = {}
    for iterable, view, kind in sources:
        place, ty = places[iterable], b.prog.types[iterable]
        gone = None
        if view is not None:
            assert isinstance(ty, DictT)
            if iterable not in heads:
                entries = place.project(Field("gone"))
                gone = iterated(b, entries, dict_fields(ty)["gone"], iterable, RefKind.SHARED)
            place, ty = place.project(Field(view.value)), dict_fields(ty)[view.value]
        items.append(iterated(b, place, ty, iterable, kind))
        if gone is not None:
            b.gone[items[-1]] = gone
        heads.setdefault(iterable, items[-1])
    return Sources(items, list(heads.values()), owned)


def iterated(b: BodyBuilder, place: Place, ty: Type, iterable: ast.expr, kind: RefKind) -> Local:
    local = b.temp(ty, iterable, kind, Kind.ITER)
    b.push(Assign(Place(local), Ref(place, kind), span_of(iterable)))
    return local


def iterate(b: BodyBuilder, s: ast.For, sources: Sources, enter: Callable[[list[Local], Local], None]) -> None:
    end_statement(b, s)
    items = sources.items
    first, *others = sources.heads

    def bound() -> Operand:
        length = length_of(b, first, span_of(s))
        for other in others:
            shorter = b.temp(INT, s.iter)
            b.emit_call(Intrinsic.MIN, [length, length_of(b, other, span_of(s))], Place(shorter), None, span_of(s))
            length = Copy(Place(shorter))
        return length

    def step(counter: Local) -> None:
        enter(items, counter)

    if b.prog.for_loops[s].backward and b.prog.for_loops[s].kind is not LoopKind.STR:
        run = partial(backward_loop, b, s, bound, step)
    else:
        run = partial(counted_loop, b, s, Constant(0, INT), bound, step)
    owning_loop(b, s, run, lambda: sources.owned)


def stmt_Break(b: BodyBuilder, s: ast.Break) -> None:
    leave_scopes(b, len(b.loops))
    break_loop(b)


def break_loop(b: BodyBuilder) -> None:
    b.loops[-1].breaks.append(b.current)
    b.current = b.new_block()


def stmt_Continue(b: BodyBuilder, s: ast.Continue) -> None:
    leave_scopes(b, len(b.loops))
    b.loops[-1].continues.append(b.current)
    b.current = b.new_block()
