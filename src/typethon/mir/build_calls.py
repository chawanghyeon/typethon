import ast
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.conversions import conversion
from typethon.middle.program import FOLDED, IN_PLACE, CallTarget, FnDef, InstanceOf, Intrinsic, NewException
from typethon.middle.special import MADE_IN_ORDER, SHOWING
from typethon.middle.types import (
    BOOL,
    CHANGED_KIND,
    EXCEPTION,
    INT,
    INT_MAX,
    NONE,
    ClassT,
    DictT,
    EnumT,
    IterT,
    Kind,
    ListT,
    Mode,
    NamedT,
    OptT,
    SetT,
    is_copy,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    BinaryOp,
    ClassTest,
    Constant,
    Copy,
    Delete,
    Drop,
    Field,
    Local,
    Make,
    Move,
    Operand,
    Place,
    Raise,
    RefKind,
    Use,
)
from typethon.mir.build_await import gather_into
from typethon.mir.build_checks import guard_int
from typethon.mir.build_displays import first_found, fold, join_items
from typethon.mir.build_loops import advance, iterator_ref
from typethon.mir.build_order import after_keys, argument_order, detached_from, in_order
from typethon.mir.build_places import (
    address,
    borrow_into,
    hold_twins,
    holding_of,
    into,
    is_global,
    local_named,
    operand_of,
    read_type,
    shown_operand,
    type_of,
    value_of,
    viewing,
    work_out_first,
)
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.astutil import stands_for
from typethon.syntax.calls import call_args
from typethon.syntax.expressions import impure, named


def holds_member(op: str, tested: Place, member: int, line: int) -> BinaryOp:
    return BinaryOp(op, Copy(tested.project(Field("tag"))), Constant(member, INT), line)


ORDERING = (Intrinsic.SORT_BY, Intrinsic.SORTED, Intrinsic.SORTED_BY)
STARTING = ("range", "enumerate", "zip", "reversed")
VIEWS = ("keys", "values", "items")


def only_starts(b: BodyBuilder, e: ast.expr) -> bool:
    if not isinstance(e, ast.Call):
        return not impure(e)
    viewed = [e.func.value] if isinstance(e.func, ast.Attribute) else []
    view = isinstance(e.func, ast.Attribute) and e.func.attr in VIEWS
    over_dict = view and isinstance(b.prog.types.get(viewed[0]), DictT)
    starts = named(e.func, STARTING) or isinstance(b.prog.types.get(e), IterT) or over_dict
    return starts and all(only_starts(b, part) for part in [*viewed, *call_args(e)])


def drawn_late(b: BodyBuilder, source: ast.expr) -> bool:
    written = stands_for(source)
    if not isinstance(source, ast.ListComp | ast.GeneratorExp) or isinstance(written, ast.ListComp):
        return False
    listed = isinstance(written, ast.Call) and named(written.func, ("list",))
    return not listed and only_starts(b, source.generators[0].iter)


def order_given(b: BodyBuilder, e: ast.Call) -> ast.expr | None:
    reverse = b.prog.arguments[e][-1] if b.prog.calls[e] in ORDERING else None
    return None if isinstance(reverse, ast.Constant) else reverse


def before_items(b: BodyBuilder, e: ast.Call) -> None:
    keyed, reverse = b.prog.keyed.get(e), order_given(b, e)
    hidden = None if keyed is None else keyed.hidden
    sources = [hidden[1]] if hidden is not None else e.args
    late = any(drawn_late(b, source) for source in sources)
    if reverse is not None and late:
        work_out_first(b, reverse)
    if hidden is not None:
        hide(b, *hidden)
    hold_twins(b, e)
    if reverse is not None and keyed is not None and not late:
        work_out_first(b, reverse)


def into_Call(b: BodyBuilder, e: ast.Call, dest: Place) -> None:
    call_expr(b, e, dest)


def defaults_in_order(
    b: BodyBuilder, target: CallTarget, args: list[ast.expr], written: list[ast.expr]
) -> list[ast.expr]:
    func = b.prog.funcs.get(target.name) if isinstance(target, FnDef) else None
    names = None if func is None else vars(func.node).get(MADE_IN_ORDER)
    if func is None or names is None:
        return [a for a in args if a not in written]
    given = dict(zip([p.name for p in func.params], args, strict=True))
    return [given[name] for name in names if given[name] not in written]


def call_expr(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    target = b.prog.calls[e]
    if target is Intrinsic.JOIN and isinstance(e.args[0], ast.GeneratorExp):
        join_items(b, e, dest)
        return
    before_items(b, e)
    if target is Intrinsic.SORTED_BY and e in b.prog.lent_items:
        viewing(b, dest)
    if built_apart(b, e, target, dest):
        return
    assert not isinstance(target, InstanceOf)
    call = b.next_call()
    receiver = [e.func.value] if isinstance(e.func, ast.Attribute) and e in b.prog.receivers else []
    args = [*receiver, *b.prog.arguments.get(e, e.args)]
    evaluated = detached_from(b, receiver[0], args[1:]) if receiver and target in IN_PLACE else {}
    written = [a for a in [*receiver, *call_args(e)] if a in args]
    order = [*written, *defaults_in_order(b, target, args, written)]
    order, keys = argument_order(b, e, order)
    left = [a for a in dict.fromkeys(order) if a not in evaluated]
    read = partial(shown_operand if target in SHOWING else operand_of, call=call)
    made = after_keys(b, left, keys, read) if keys else in_order(b, left, read, call)
    evaluated.update(zip(left, made, strict=True))
    ops = [evaluated[a] for a in args]
    if isinstance(target, ClassT | SetT | NamedT):
        assert dest is not None
        b.push(Assign(dest, Aggregate(target, tuple(ops)), span_of(e)))
        return
    if isinstance(target, EnumT):
        b.emit_call(Intrinsic.ENUM_OF, ops, dest, call, span_of(e))
        return
    found = conversion(target, *(read_type(b, a) for a in args)) if args else None
    if found is not None and found.guard is not None:
        guard_int(b, found.guard, tuple(ops), e, span_of(e))
    b.emit_call(target, ops, dest, call, span_of(e))


def folds(b: BodyBuilder, e: ast.Call) -> bool:
    given = b.prog.arguments.get(e, e.args)
    return bool(given) and isinstance(given[0], ast.GeneratorExp) and b.prog.comprehensions[given[0]][2] in FOLDED


def built_apart(b: BodyBuilder, e: ast.Call, target: CallTarget, dest: Place | None) -> bool:
    if target is Intrinsic.SET_OF and isinstance(e.args[0], ast.GeneratorExp):
        assert dest is not None
        into(b, e.args[0], dest)
    elif target is Intrinsic.SORTED and isinstance(e.args[0], ast.GeneratorExp):
        sorted_apart(b, e, dest)
    elif folds(b, e):
        fold(b, e, dest)
    elif isinstance(target, InstanceOf):
        instance_test(b, e, target, dest)
    elif isinstance(target, NewException):
        make_exception(b, e, target, dest)
    elif target is Intrinsic.NEXT:
        next_into(b, e, dest)
    elif target is Intrinsic.RETURNED:
        returned_into(b, e, dest)
    elif target is Intrinsic.GATHER_OF:
        gather_into(b, e, dest)
    else:
        return False
    return True


def read_late(b: BodyBuilder, e: ast.expr) -> bool:
    if isinstance(e, ast.Name):
        return not is_copy(type_of(b, e)) and not is_global(b, local_named(b, e))
    return isinstance(e, ast.Constant)


def default_first(b: BodyBuilder, e: ast.Call) -> Operand | None:
    return None if len(e.args) == 1 or read_late(b, e.args[1]) else value_of(b, e.args[1])


def drop_unused(b: BodyBuilder, given: Operand | None, where: Span) -> None:
    if isinstance(given, Move):
        b.drop_owned(given.place.local, where)


def default_into(b: BodyBuilder, e: ast.Call, given: Operand | None, dest: Place | None) -> None:
    where = span_of(e)
    if dest is None:
        drop_unused(b, given, where)
    elif type_of(b, e.args[1]) == NONE:
        b.push(Assign(dest, Aggregate(type_of(b, e), ()), where))
    else:
        b.push(Assign(dest, Use(value_of(b, e.args[1]) if given is None else given), where))


def first_or(
    b: BodyBuilder, e: ast.Call, source: ast.GeneratorExp
) -> tuple[Operand | None, Local, Local, Callable[[], None]]:
    given: list[Operand | None] = []
    if impure(source.generators[0].iter):
        b.sourced[b.prog.comprehensions[source][1]] = lambda: given.append(default_first(b, e))
    else:
        given.append(default_first(b, e))
    item, more, take = first_found(b, source)
    return given[0], item, more, take


def next_into(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    where, source = span_of(e), e.args[0]
    take: Callable[[], None] | None = None
    if isinstance(source, ast.GeneratorExp):
        given, item, more, take = first_or(b, e, source)
    else:
        given = default_first(b, e) if isinstance(source, ast.Name) else None
        ref, held = iterator_ref(b, source, Kind.TEMP)
        if held is not None:
            b.scope.append(held)
            given = default_first(b, e)
        item, more = advance(b, ref, e, where)
    t, item_type = type_of(b, e), b.locals[item].ty

    def taken() -> None:
        drop_unused(b, given, where)
        if take is not None:
            take()
        if dest is None:
            b.drop_owned(item, where)
            return
        value = moved(Place(item), item_type)
        wrapped = isinstance(t, OptT) and t != item_type
        b.push(Assign(dest, Aggregate(t, (value,)) if wrapped else Use(value), where))

    def ended() -> None:
        b.push(Delete(Place(item), where))
        if len(e.args) == 1:
            b.emit_call(Raise("StopIteration"), [], None, None, where)
            b.dead_end()
        else:
            default_into(b, e, given, dest)

    b.diamond(Copy(Place(more)), taken, ended, where)


def returned_into(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    assert dest is not None
    if named(e.func, ("$stopped",)):
        stopped_into(b, e, dest)
        return
    assert b.ended is not None
    b.emit_call(Intrinsic.RETURNED, [Copy(Place(b.ended))], dest, None, span_of(e))


def stopped_into(b: BodyBuilder, e: ast.Call, dest: Place) -> None:
    where, t = span_of(e), type_of(b, e)
    ref, _ = iterator_ref(b, e.args[0], Kind.TEMP)
    iterator = b.locals[ref].ty
    assert isinstance(iterator, IterT)
    result, finished = iterator.result, b.temp(BOOL, e)
    b.emit_call(Intrinsic.FINISHED, [Copy(Place(ref))], Place(finished), None, where)

    def taken() -> None:
        value = b.temp(result, e)
        b.emit_call(Intrinsic.RETURNED, [Copy(Place(ref))], Place(value), None, where)
        given = moved(Place(value), result)
        b.push(Assign(dest, Use(given) if t == result else Aggregate(t, (given,)), where))

    def absent() -> None:
        b.push(Assign(dest, Aggregate(t, ()), where))

    b.diamond(Copy(Place(finished)), taken, absent, where)


def make_exception(b: BodyBuilder, e: ast.Call, target: NewException, dest: Place | None) -> None:
    made = b.result_place(dest, EXCEPTION, e)
    call = b.next_call()
    given = [operand_of(b, a, call) for a in e.args]
    b.emit_call(Make(target.error), given, made, call, span_of(e))


def instance_test(b: BodyBuilder, e: ast.Call, target: InstanceOf, dest: Place | None) -> None:
    if dest is None:
        return
    where = span_of(e)
    if target.never:
        b.push(Assign(dest, Use(Constant(False, BOOL)), where))
        return
    if target.always and not target.optional:
        b.push(Assign(dest, Use(Constant(True, BOOL)), where))
        return
    caught = holding_of(b, e.args[0])
    tested = address(b, e.args[0]) if caught is None else Place(caught)
    if not target.optional:
        class_test(b, tested, target, dest, where)
        return
    present = Copy(tested.project(Field("has")))
    b.push(Assign(dest, Use(present), where))
    if not target.always:
        test = partial(class_test, b, tested.project(Field("val")), target, dest, where)
        b.diamond(Copy(dest), test, lambda: None, where)


def class_test(b: BodyBuilder, tested: Place, target: InstanceOf, dest: Place, where: Span) -> None:
    if not target.variants:
        b.push(Assign(dest, ClassTest(tested, target.cls), where))
        return
    for member in target.ruled_out:
        unchanged = holds_member("NotEq", tested, member, where.line)
        b.assert_holds(unchanged, "the member held", CHANGED_KIND, where, "RuntimeError")
    first, *others = [holds_member("Eq", tested, member, where.line) for member in target.variants]
    b.push(Assign(dest, first, where))
    for other in others:
        b.diamond(Copy(dest), lambda: None, partial(b.push, Assign(dest, other, where)), where)


def hide(b: BodyBuilder, name: str, source: ast.expr) -> None:
    local = b.vars[name]
    b.push(Drop(Place(local), span_of(source)))
    if b.prog.uses[source] is Mode.OWN:
        into(b, source, Place(local))
    elif b.locals[local].shallow:
        view_into(b, source, Place(local))
    else:
        b.emit_call(Intrinsic.COPY, [operand_of(b, source)], Place(local), None, span_of(source))


def view_into(b: BodyBuilder, source: ast.expr, dest: Place) -> None:
    call, where = b.next_call(), span_of(source)
    seq = b.temp(b.prog.types[source], source, RefKind.SHARED)
    borrow_into(b, source, seq, call)
    whole: list[Operand] = [Copy(Place(seq)), Constant(0, INT), Constant(INT_MAX, INT)]
    b.emit_call(Intrinsic.LIST_VIEW, whole, dest, call, where)


def sorted_apart(b: BodyBuilder, e: ast.Call, dest: Place | None) -> None:
    source, reverse = b.prog.arguments[e]
    t = b.prog.types[e]
    assert isinstance(t, ListT)
    dest = b.result_place(dest, t, e)
    into(b, source, dest)
    call, where = b.next_call(), span_of(e)
    items = b.ref_to(dest, t, RefKind.MUT, call, where)
    b.emit_call(Intrinsic.SORT, [items, operand_of(b, reverse, call)], None, call, where)
