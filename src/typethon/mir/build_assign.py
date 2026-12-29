import ast
from collections.abc import Callable

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.function_names import MATCH_SUBJECT, SWAP_LOCAL
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import SET_OPERATORS, Destructure, Inline
from typethon.middle.types import (
    INT,
    TEXTS,
    ClassT,
    DictT,
    FrozenSetT,
    Kind,
    ListT,
    Mode,
    SetT,
    Type,
    immutable,
    is_copy,
    of_any_length,
)
from typethon.mir.body import (
    Assign,
    BinaryOp,
    Call,
    Copy,
    Drop,
    Field,
    Index,
    Keep,
    Local,
    LocalDecl,
    Move,
    Operand,
    Place,
    RefKind,
    Use,
)
from typethon.mir.build_calls import call_expr
from typethon.mir.build_checks import check_bounds, guard_int, list_parts, op_name, within_reach
from typethon.mir.build_order import detached_from
from typethon.mir.build_places import (
    address,
    borrow,
    concatenation,
    detached,
    guard_of,
    into,
    is_stored,
    keyed_call,
    library_binary,
    local_named,
    operand_of,
    owner_of,
    place_of,
    read_type,
    settle,
    slice_operands,
    standing,
    steadied,
    type_of,
    value_of,
    variable,
    wrapped_part,
)
from typethon.mir.build_scopes import end_statement, keep_scope, shares_source
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.expressions import access_path, same_expression, takes_slice


def call_rewritten(b: BodyBuilder, target: ast.expr) -> None:
    call = b.prog.rewrites[target].call
    assert isinstance(call, ast.Call)
    call_expr(b, call, None)


def tuple_targets(s: ast.Assign | ast.AnnAssign) -> tuple[list[ast.expr], ast.expr]:
    assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
    return s.targets[0].elts, s.value


def changed_in_place(op: ast.operator, t: Type) -> bool:
    if isinstance(t, FrozenSetT):
        return False
    return isinstance(t, SetT | DictT) or (isinstance(op, ast.Add) and (isinstance(t, ListT) or t in TEXTS))


def rebinding(s: ast.AugAssign, t: Type, given: Type) -> Intrinsic | Inline:
    if isinstance(t, SetT):
        return SET_OPERATORS[type(s.op)][0]
    library = library_binary(s.op, t, given)
    if library is not None:
        return library
    return Intrinsic.REPEAT if isinstance(s.op, ast.Mult) else concatenation(t)


def stmt_Assign(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    target = s.targets[0] if isinstance(s, ast.Assign) else s.target
    assert s.value is not None
    kind = b.prog.destructures.get(s)
    if kind is not None:
        DESTRUCTURES[kind](b, s)
        return
    once = b.prog.once.get(s)
    if once is not None:
        settle(b, target, s.value, once)
    if target in b.prog.rewrites:
        call_rewritten(b, target)
    else:
        assign_value(b, target, s.value)
    keep_scope(b, target)
    end_statement(b, s)


def assign_value(b: BodyBuilder, target: ast.expr, value: ast.expr) -> None:
    if isinstance(target, ast.Name) and b.locals[variable(b, target)].kind is Kind.BORROW:
        borrow(b, value, Place(variable(b, target)), span_of(target))
        return
    if takes_slice(target):
        store_slice(b, value, target)
        return
    store(b, target, value_of(b, value), type_of(b, value))


def store_slice(b: BodyBuilder, value: ast.expr, target: ast.Subscript) -> None:
    assert isinstance(target.slice, ast.Slice)
    call = b.next_call()
    apart = detached_from(b, target.value, [value])
    source = apart.get(value) or operand_of(b, value, call)
    items = operand_of(b, target.value, call)
    change = Intrinsic.SPLICE_MOVE if b.prog.uses[value] is Mode.OWN else Intrinsic.SPLICE
    b.emit_call(change, [items, *slice_operands(b, target.slice), source], None, call, span_of(target))


def store(b: BodyBuilder, target: ast.expr, op: Operand, t: Type) -> None:
    if not (isinstance(target, ast.Subscript) and isinstance(b.prog.types[target.value], DictT)):
        dest = place_of(b, target)
        end = dest.projection[-1:]
        if end and isinstance(end[0], Index):
            dest = Place(dest.local, (*dest.projection[:-1], Index(end[0].local, end[0].line, store=True)))
        b.overwrite(dest, op, t, span_of(target))
        return
    call, args = keyed_call(b, target, address(b, target.value), RefKind.MUT, span_of(target))
    b.emit_call(Intrinsic.DICT_SET, [*args, op], None, call, span_of(target))


def stmt_Delete(b: BodyBuilder, s: ast.Delete) -> None:
    for target in s.targets:
        if isinstance(target, ast.Name):
            local = variable(b, target)
            hidden = target.id.startswith("$") and target.id not in b.sources
            if hidden and b.locals[local].kind is Kind.GLOBAL:
                continue
            b.delete(local, span_of(s), True, hidden)
            if target.id.startswith(MATCH_SUBJECT):
                b.gathered.append(local)
            b.scope += b.sources.pop(target.id, [])
            continue
        assert isinstance(target, ast.Subscript)
        if target in b.prog.rewrites:
            call_rewritten(b, target)
        else:
            delete_item(b, target, span_of(s))
    end_statement(b, s)


def delete_item(b: BodyBuilder, target: ast.Subscript, where: Span) -> None:
    if isinstance(target.slice, ast.Slice):
        call = b.next_call()
        items = operand_of(b, target.value, call)
        b.emit_call(Intrinsic.LIST_DEL_SLICE, [items, *slice_operands(b, target.slice)], None, call, where)
        return
    call, ops = keyed_call(b, target, address(b, target.value), RefKind.MUT, span_of(target.value))
    removed = b.typed_temp(target)
    name = Intrinsic.LIST_DEL if isinstance(b.prog.types[target.value], ListT) else Intrinsic.DICT_POP
    b.emit_call(name, ops, Place(removed), call, where)
    b.drop_owned(removed, where)


def names_owner(b: BodyBuilder, place: Place) -> bool:
    decl = b.locals[place.local]
    owned = not place.projection and decl.ref is None and decl.kind in (Kind.LOCAL, Kind.OWN)
    return owned and not immutable(decl.ty)


def hand_on(b: BodyBuilder, to: Local, source: Local, at: ast.expr) -> None:
    b.overwrite(Place(to), Move(Place(source), span_of(at), at), b.locals[to].ty, span_of(at))


def set_aside(b: BodyBuilder, local: Local, name: str | None, at: ast.expr) -> Local:
    decl, aside = b.locals[local], len(b.locals)
    b.locals.append(LocalDecl(decl.ty, Kind.LOCAL, decl.named_by, name))
    hand_on(b, aside, local, at)
    return aside


def exchange_names(b: BodyBuilder, names: list[Local], values: list[ast.expr]) -> None:
    held = zip(names, reversed(values), strict=True)
    asides = [set_aside(b, name, b.locals[name].name, at) for name, at in held]
    for name, aside, at in zip(names, reversed(asides), values, strict=True):
        hand_on(b, name, aside, at)
    b.asides.update(asides)


def exchange_places(b: BodyBuilder, places: list[Place], s: ast.Assign | ast.AnnAssign) -> None:
    targets, value = tuple_targets(s)
    assert isinstance(value, ast.Tuple)
    t, call, apart = b.prog.types[targets[0]], b.next_call(), places[0].local != places[1].local
    given = zip(places, reversed(value.elts), strict=True)
    named = {place.local: at for place, at in given if apart and names_owner(b, place)}
    places = [within_reach(b, place) for place in reversed(places)][::-1]
    taken = {local: set_aside(b, local, SWAP_LOCAL, at) for local, at in named.items()}
    held = [Place(taken[place.local]) if place.local in taken else place for place in places]
    args = [b.ref_to(place, t, RefKind.MUT, call, span_of(e)) for place, e in zip(held, targets, strict=True)]
    target = b.new_block()
    b.terminate(Call(Intrinsic.SWAP, tuple(args), None, target, call, span_of(s)))
    b.current = target
    for local, aside in taken.items():
        hand_on(b, local, aside, named[local])


def swap(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    (left, right), value = tuple_targets(s)
    assert isinstance(value, ast.Tuple)
    second = place_of(b, right)
    within_reach(b, second)
    first = place_of(b, left)
    places = [first, second]
    if (
        isinstance(left, ast.Subscript)
        and isinstance(right, ast.Subscript)
        and isinstance(b.prog.types[left.value], ListT | DictT)
        and same_expression(left.value, right.value)
    ):
        call, i, j = b.next_call(), first.projection[-1], second.projection[-1]
        assert isinstance(i, Index) and isinstance(j, Index)
        whole = first.outer
        for index in (k for k in (j, i) if k.checked):
            check_bounds(b, whole, index)
        items = b.ref_to(whole, ListT(b.prog.types[left]), RefKind.MUT, call, span_of(left))
        args = [items, Copy(Place(i.local)), Copy(Place(j.local))]
        b.emit_call(Intrinsic.LIST_SWAP, args, None, call, span_of(s))
    elif first.local != second.local and names_owner(b, first) and names_owner(b, second):
        exchange_names(b, [first.local, second.local], value.elts)
    else:
        exchange_places(b, places, s)
    end_statement(b, s)


def take(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    (name, place), value = tuple_targets(s)
    assert isinstance(value, ast.Tuple)
    if any(isinstance(part, ast.Subscript) for part in access_path(place)):
        within_reach(b, place_of(b, place))
    given = value_of(b, value.elts[1])
    store(b, name, given, type_of(b, value.elts[1]))
    swap(b, s)


def split(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    targets, value = tuple_targets(s)
    assert isinstance(value, ast.Tuple)
    for target, part in zip(targets, value.elts, strict=True):
        assign_value(b, target, part)
    end_statement(b, s)


def unpack(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    targets, value = tuple_targets(s)
    whole = b.typed_temp(value)
    into(b, value, Place(whole))
    source = b.prog.types[value]
    names = list(b.prog.classes[source.name].fields) if isinstance(source, ClassT) else None
    for j, target in enumerate(targets):
        t = b.prog.types[target]
        part = moved(Place(whole, (Field(names[j] if names else str(j)),)), t)
        wrap = b.prog.wraps.get(target)
        if wrap is not None:
            part, t = wrapped_part(b, target, part, t, wrap), wrap
        store(b, target, part, t)
    end_statement(b, s)


def unpack_items(b: BodyBuilder, s: ast.Assign | ast.AnnAssign) -> None:
    targets, value = tuple_targets(s)
    t, where = b.prog.types[value], span_of(s)
    assert of_any_length(t)
    elem = t.elem
    whole = standing(b, value) if immutable(elem) else b.result_place(None, t, value)
    if not immutable(elem):
        into(b, value, whole)
    for target, part in zip(targets, list_parts(b, whole, t, targets, where), strict=True):
        wrap = b.prog.wraps.get(target)
        given = moved(Place(part), elem)
        op, stored = (given, elem) if wrap is None else (wrapped_part(b, target, given, elem, wrap), wrap)
        store(b, target, op, stored)
    end_statement(b, s)


DESTRUCTURES: dict[Destructure, Callable[[BodyBuilder, ast.Assign | ast.AnnAssign], None]] = {
    Destructure.SWAP: swap,
    Destructure.UNPACK: unpack,
    Destructure.SPLIT: split,
    Destructure.TAKE: take,
    Destructure.ITEMS: unpack_items,
}


def held_first(b: BodyBuilder, target: ast.expr, stored: Place) -> Place:
    held = b.given.pop(target, None)
    if held is None:
        return stored
    if b.locals[held.local].owns_heap:
        b.scope.append(held.local)
    return held


def put_back(b: BodyBuilder, target: ast.expr, stored: Place, t: Type) -> None:
    held = b.given.pop(target, None)
    if held is not None:
        b.overwrite(stored, moved(held, t), t, span_of(target))


def stmt_AugAssign(b: BodyBuilder, s: ast.AugAssign) -> None:
    t = b.prog.types[s.target]
    dest = steadied(b, place_of(b, s.target), s.target)
    where = span_of(s.target)
    guard = None if s.target in b.given else guard_of(b, owner_of(s.target) if is_copy(t) else s.target, s.value)
    if is_copy(t):
        old = b.temp(t, s.target)
        b.push(Assign(Place(old), Use(Copy(held_first(b, s.target, dest))), where))
        v = guarded_operand(b, s.value, guard)
        library = library_binary(s.op, t, read_type(b, s.value))
        if library is not None:
            made = Place(b.temp(t, s.target))
            b.emit_call(library, [Copy(Place(old)), v], made, None, where)
            b.push(Assign(dest, Use(Copy(made)), where))
        else:
            if (t, read_type(b, s.value)) == (INT, INT):
                guard_int(b, op_name(s.op), (Copy(Place(old)), v), s, where)
            b.push(Assign(dest, BinaryOp(op_name(s.op), Copy(Place(old)), v, s.lineno), where))
    elif changed_in_place(s.op, t):
        put_back(b, s.target, dest, t)
        apart = detached_from(b, s.target, [s.value])
        if not apart and borrowed_beside(b, dest, s.value):
            apart = {s.value: detached(b, s.value, span_of(s.value))}
        v = guarded_operand(b, s.value, guard, apart)
        target = b.ref_to(dest, t, RefKind.MUT, None, where)
        poured = Intrinsic.ABSORB if b.prog.uses[s.value] is Mode.OWN else Intrinsic.EXTEND
        change = SET_OPERATORS[type(s.op)][1] if isinstance(t, SetT) else poured
        b.emit_call(change, [target, v], None, None, where)
    else:
        v = guarded_operand(b, s.value, guard)
        joined = b.temp(t, s.target)
        left = b.ref_to(held_first(b, s.target, dest), t, RefKind.SHARED, None, where)
        b.emit_call(rebinding(s, t, type_of(b, s.value)), [left, v], Place(joined), None, where)
        b.push(Drop(dest, where))
        b.push(Assign(dest, Use(Move(Place(joined))), where))
    end_statement(b, s)


def guarded_operand(
    b: BodyBuilder, value: ast.expr, guard: Keep | None, apart: dict[ast.expr, Operand] | None = None
) -> Operand:
    op = (apart or {}).get(value) or operand_of(b, value)
    if guard is not None:
        b.push(guard)
    return op


def borrowed_beside(b: BodyBuilder, dest: Place, value: ast.expr) -> bool:
    root = local_named(b, access_path(value)[0]) if is_stored(b, value) else None
    if root is None or b.prog.uses[value] is Mode.OWN or b.locals[dest.local].kind is not Kind.UPDATE:
        return False
    return b.locals[root].kind in (Kind.LOOP, Kind.BORROW) and shares_source(b, root, dest.local)
