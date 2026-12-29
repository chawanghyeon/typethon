import ast
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import span_of
from typethon.middle.format_spec import AS_IS, given_arguments
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FOLD_ENDS, FOLDED, GATHERED, Collect, FunctionValue, Gather, Steps, accumulator
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    STR,
    ClosureT,
    EnumT,
    Kind,
    ListT,
    Mode,
    OptT,
    TupleT,
    immutable,
    is_copy,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    BinaryOp,
    Constant,
    Copy,
    Deref,
    Keep,
    Local,
    Operand,
    Place,
    RefKind,
    Rvalue,
    UnaryOp,
    Use,
)
from typethon.mir.build_checks import length_of_place, take_last
from typethon.mir.build_loops import break_loop
from typethon.mir.build_order import changed_beside, in_order
from typethon.mir.build_places import (
    address,
    held_ref,
    hold_twins,
    into,
    is_stored,
    operand_of,
    shown_operand,
    standing,
    temp_place,
    truth_of,
    type_of,
    value_of,
    value_place,
    var_place,
    variable,
    viewing,
)
from typethon.mir.build_scopes import build_block, end_statement, release_since
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.astutil import is_looped
from typethon.syntax.expressions import dict_entries
from typethon.syntax.walk import walk


def refilter(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    assert isinstance(e, ast.ListComp)
    numbers = temp_place(b, b.prog.refilters[e])
    call = b.next_call()
    read = b.ref_to(numbers, ListT(INT), RefKind.SHARED, call, span_of(e))
    source = operand_of(b, e.generators[0].iter, call)
    b.emit_call(Intrinsic.LIST_KEEP, [source, read], dest, call, span_of(e))


def into_ListComp(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    if e in b.prog.refilters:
        refilter(b, e, dest)
        return
    name, _, mode = b.prog.comprehensions[e]
    t = b.locals[b.vars[name]].ty
    start = (
        Aggregate(t, ()) if mode in GATHERED else Use(Constant("" if mode is Gather.JOIN else mode is Gather.ALL, t))
    )
    local = comprehend(b, e, start)
    b.push(Assign(dest, Use(moved(Place(local), t)), span_of(e)))
    if b.locals[local].kind is Kind.GATHER:
        viewing(b, dest)


def comprehend(b: BodyBuilder, e: ast.expr, start: Rvalue) -> Local:
    name, loop, _ = b.prog.comprehensions[e]
    hold_twins(b, e)
    local = b.vars[name]
    saved, b.scope = b.scope, []
    b.drop_owned(local, span_of(e))
    b.push(Assign(Place(local), start, span_of(e)))
    build_block(b, [loop])
    targets = {key for n in walk(loop) if isinstance(n, ast.For) for key in b.prog.bindings.targets(n.target)}
    b.scope = named = [b.vars[key] for key in sorted(targets) if key in b.vars and b.locals[b.vars[key]].owns_heap]
    release_since(b, 0, local, span_of(e))
    b.gathered += [local, *(target for target in named if target not in b.scope)]
    b.scope = saved
    return local


def fold(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    generator = e.args[0]
    assert isinstance(generator, ast.GeneratorExp)
    name, _, mode = b.prog.comprehensions[generator]
    acc, t = b.locals[b.vars[name]].ty, b.prog.types[e]
    start = operand_of(b, e.args[1]) if len(e.args) == 2 else Constant(0, INT)
    default = [operand_of(b, kw.value) for kw in e.keywords]
    begin = (
        Aggregate(acc, ())
        if isinstance(acc, OptT)
        else Aggregate(acc, (start, Constant(0.0, FLOAT)))
        if isinstance(acc, TupleT)
        else Use(start)
    )
    total, where = moved(Place(comprehend(b, generator, begin)), acc), span_of(e)
    dest = b.result_place(dest, t, e)
    if acc == t:
        b.push(Assign(dest, Use(total), where))
        return
    end = Intrinsic.FOLD_OR if default else FOLD_ENDS[mode]
    b.emit_call(end, [total, *default], dest, None, where)


def first_found(b: BodyBuilder, e: ast.expr) -> tuple[Local, Local, Callable[[], None]]:
    where = span_of(e)
    found = Place(comprehend(b, e, Aggregate(accumulator(Gather.FIRST, type_of(b, e)), ())))
    t = b.locals[found.local].ty
    count, more, item = b.temp(INT, e), b.temp(BOOL, e), b.temp(type_of(b, e), e)
    b.emit_call(Intrinsic.LEN, [b.ref_to(found, t, RefKind.SHARED, None, where)], Place(count), None, where)
    b.push(Assign(Place(more), BinaryOp("Gt", Copy(Place(count)), Constant(0, INT), where.line), where))
    return item, more, lambda: take_last(b, found, t, item, where)


def stmt_Steps(b: BodyBuilder, s: Steps) -> None:
    build_block(b, s.body)


def add_to(b: BodyBuilder, s: Collect, acc: Place, change: Intrinsic, parts: list[ast.expr]) -> None:
    call = b.next_call()
    ops = [*(kept_apart(b, part, call) for part in parts[:-1]), operand_of(b, parts[-1], call)]
    ref = b.ref_to(acc, b.locals[acc.local].ty, RefKind.MUT, call, span_of(s))
    b.emit_call(change, [ref, *ops], None, call, span_of(s))
    end_statement(b, s)


def kept_apart(b: BodyBuilder, e: ast.expr, call: int) -> Operand:
    if b.prog.uses[e] is Mode.OWN:
        return value_of(b, e)
    t = type_of(b, e)
    return value_of(b, e) if is_copy(t) else b.ref_to(temp_place(b, e), t, RefKind.SHARED, call, span_of(e))


def lent_ref(b: BodyBuilder, value: ast.expr) -> Local:
    if isinstance(value, ast.Name) and value not in b.prog.unwrapped:
        return variable(b, value)
    return held_ref(b, value)


def lend_item(b: BodyBuilder, s: Collect, acc: Local) -> None:
    *keys, value = s.parts()
    where, call = span_of(s), b.next_call()
    ops = [kept_apart(b, key, call) for key in keys]
    item = lent_ref(b, value)
    b.push(Keep(acc, Place(item, (Deref(),)), where))
    ref = b.ref_to(Place(acc), b.locals[acc].ty, RefKind.MUT, call, where)
    how = Intrinsic.DICT_SET_LENT if keys else Intrinsic.APPEND_LENT
    b.emit_call(how, [ref, *ops, Copy(Place(item))], None, call, where)
    end_statement(b, s)


def stmt_Collect(b: BodyBuilder, s: Collect) -> None:
    local = b.vars[s.target]
    if s.parts()[-1] in b.prog.lent_items:
        lend_item(b, s, local)
        return
    if s.mode in (Gather.POUR, Gather.MERGE):
        moved_in = b.prog.uses[s.value] is Mode.OWN
        add_to(b, s, Place(local), Intrinsic.ABSORB if moved_in else Intrinsic.EXTEND, [s.value])
        return
    if s.mode is Gather.UNITE:
        add_to(b, s, Place(local), Intrinsic.UPDATE, [s.value])
        return
    if s.mode is Gather.JOIN:
        join_item(b, s, Place(local))
        return
    steps = GATHERED | FOLDED
    if s.mode not in steps:
        found_item(b, s, local)
        return
    add_to(b, s, Place(local), steps[s.mode], s.parts())
    if s.mode is Gather.FIRST:
        break_loop(b)
    elif s.limit is not None:
        stop_at(b, s, Place(local), s.limit)


def stop_at(b: BodyBuilder, s: Collect, held: Place, limit: int) -> None:
    where, full = span_of(s), b.temp(BOOL, s.value)
    enough = BinaryOp("GtE", length_of_place(b, held, where), Constant(limit, INT), where.line)
    b.push(Assign(Place(full), enough, where))
    b.diamond(Copy(Place(full)), partial(break_loop, b), lambda: None, where)


def join_items(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    assert isinstance(e.func, ast.Attribute)
    sep = operand_of(b, e.func.value)
    flag = b.temp(BOOL, e)
    b.push(Assign(Place(flag), Use(Constant(True, BOOL)), span_of(e)))
    generator = e.args[0]
    b.joins[b.prog.comprehensions[generator][0]] = (sep, flag)
    into(b, generator, dest or Place(b.temp(STR, e)))


def join_item(b: BodyBuilder, s: Collect, acc: Place) -> None:
    sep, flag = b.joins[s.target]

    def separate() -> None:
        target = b.ref_to(acc, STR, RefKind.MUT, None, span_of(s))
        b.emit_call(Intrinsic.STR_PUSH, [target, sep], None, None, span_of(s))

    b.diamond(Copy(Place(flag)), lambda: None, separate, span_of(s))
    b.push(Assign(Place(flag), Use(Constant(False, BOOL)), span_of(s)))
    add_to(b, s, acc, Intrinsic.STR_PUSH, [s.value])


def found_item(b: BodyBuilder, s: Collect, local: Local) -> None:
    hit = truth_of(b, s.value)
    if s.mode is Gather.ALL:
        miss = b.temp(BOOL, s.value)
        b.push(Assign(Place(miss), UnaryOp("Not", hit), span_of(s)))
        hit = Copy(Place(miss))
    end_statement(b, s)

    def stop() -> None:
        b.push(Assign(Place(local), Use(Constant(s.mode is Gather.ANY, BOOL)), span_of(s)))
        break_loop(b)

    b.diamond(hit, stop, lambda: None, span_of(s))


def into_JoinedStr(b: BodyBuilder, e: ast.JoinedStr, dest: Place) -> None:
    roots = [(v, root) for v in e.values for root in given_arguments(v) if root not in b.given]
    made = [k for k, (_, root) in enumerate(roots) if not isinstance(root, ast.Name | ast.Constant)]
    first = roots[: made[-1] + 1] if made and made[-1] else []
    early: dict[ast.expr, Operand] = {}
    for v, root in first:
        if not hold_given(b, root, len(given_arguments(v)) > 1) and v not in early:
            early[v] = shown_piece(b, v, e)
    parts = [early.get(v) or shown_piece(b, v, e) for v in e.values]
    for _, root in first:
        b.given.pop(root, None)
    b.emit_call(Intrinsic.STR_BUILD, parts, dest, None, span_of(e))


def shown_piece(b: BodyBuilder, v: ast.expr, e: ast.JoinedStr) -> Operand:
    others = [other for other in e.values if other is not v]
    return b.ref_to(piece_place(b, v, others), STR, RefKind.SHARED, None, span_of(e))


def hold_given(b: BodyBuilder, root: ast.expr, spec_given: bool) -> bool:
    if root not in b.prog.types:
        return False
    t = type_of(b, root)
    if immutable(t) and not isinstance(t, EnumT):
        if spec_given:
            b.given[root] = value_place(b, root, t)
        return spec_given
    place = temp_place(b, root) if is_copy(t) else address(b, root)
    if is_stored(b, root) and not is_copy(t):
        held = b.ref_to(place, t, RefKind.SHARED, None, span_of(root))
        assert isinstance(held, Copy)
        place = held.place.project(Deref())
    b.given[root] = place
    return True


def piece_place(b: BodyBuilder, v: ast.expr, others: list[ast.expr]) -> Place:
    if isinstance(v, ast.FormattedValue) and b.prog.formats[v] == AS_IS and type_of(b, v.value) == STR:
        changed = changed_beside(b, v.value, [v.value], others)
        return value_place(b, v.value, STR) if changed else standing(b, v.value)
    piece = b.temp(STR, v)
    if isinstance(v, ast.FormattedValue):
        b.emit_call(b.prog.formats[v], [shown_operand(b, v.value)], Place(piece), None, span_of(v))
    else:
        assert isinstance(v, ast.Constant)
        b.push(Assign(Place(piece), Use(Constant(v.value, STR)), span_of(v)))
    b.scope.append(piece)
    return Place(piece)


def into_List(b: BodyBuilder, e: ast.List | ast.Tuple | ast.Set, dest: Place) -> None:
    if not gathered(b, e, dest):
        aggregate_of(b, e, e.elts, dest)


def gathered(b: BodyBuilder, e: ast.expr, dest: Place) -> bool:
    spread = e in b.prog.comprehensions
    if spread:
        into_ListComp(b, e, dest)
    return spread


def aggregate_of(b: BodyBuilder, e: ast.expr, parts: list[ast.expr], dest: Place, func: str | None = None) -> None:
    aggregate(b, e, in_order(b, parts, operand_of), dest, func)


def aggregate(b: BodyBuilder, e: ast.expr, ops: list[Operand], dest: Place, func: str | None = None) -> None:
    b.push(Assign(dest, Aggregate(b.prog.types[e], tuple(ops), func), span_of(e)))


def into_Set(b: BodyBuilder, e: ast.Set, dest: Place) -> None:
    if e not in b.prog.frozen:
        into_List(b, e, dest)
        return
    t = b.prog.types[e]
    items = b.temp(t, e)
    into_List(b, e, Place(items))
    frozen = b.ref_to(Place(items), t, RefKind.SHARED, None, span_of(e))
    made = Intrinsic.LOOPED_SET if is_looped(e) else Intrinsic.FROZEN_SET
    b.emit_call(made, [frozen], dest, None, span_of(e))
    b.scope.append(items)


def into_Dict(b: BodyBuilder, e: ast.Dict, dest: Place) -> None:
    if gathered(b, e, dest):
        return
    aggregate_of(b, e, dict_entries(e), dest)


def into_FunctionValue(b: BodyBuilder, e: FunctionValue, dest: Place) -> None:
    aggregate_of(b, e, e.captures, dest, e.func)
    if not isinstance(b.prog.types[e], ClosureT):
        return
    for name, p in zip(e.captures, b.prog.funcs[e.func].params, strict=False):
        if isinstance(name, ast.Name) and p.mode is Mode.READ and is_copy(p.type):
            b.push(Keep(dest.local, var_place(b, name), span_of(name)))
