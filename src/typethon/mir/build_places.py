import ast
from collections.abc import Callable, Iterable
from dataclasses import replace

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.key_calls import defaulted_get
from typethon.middle.program import DerivedFn, Extern, FnDef, Inline, Once, Rewrite
from typethon.middle.types import (
    BOOL,
    CHANGED_KIND,
    EXCEPTION,
    INT,
    INT_MAX,
    JSONV,
    NONE,
    ClassT,
    DictT,
    DynT,
    EnumT,
    Kind,
    ListT,
    Mode,
    NeverT,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    combined_by,
    components,
    immutable,
    is_copy,
    lent_empty,
    opaque_rules,
    wrapping,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    BinaryOp,
    BlockId,
    Constant,
    Copy,
    Deref,
    Downcast,
    Field,
    Index,
    Keep,
    Local,
    LocalDecl,
    Lookup,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    SwitchInt,
    UnaryOp,
    Use,
    indexed,
)
from typethon.mir.build_checks import check_bounds, length_of_place
from typethon.mir.build_scopes import end_statement, ends_with_code, made_since, release_since
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import access_path, impure, is_none
from typethon.syntax.walk import walk

MEMBER = (ast.Name, ast.Attribute, ast.Subscript, ast.NamedExpr)
Split = ast.If | ast.IfExp | ast.Assert


def owner_of(target: ast.expr) -> ast.expr | None:
    path = access_path(target)
    return path[-2] if len(path) > 1 else None


def concatenation(t: Type) -> Intrinsic:
    return Intrinsic.TUPLE_CONCAT if isinstance(t, TupleT) else Intrinsic.CONCAT


def library_binary(op: ast.operator, left: Type, right: Type) -> Inline | None:
    step = combined_by(opaque_rules(left, right), op, left, right)
    return None if step is None else Inline(step[1])


def library_made(e: ast.expr, owner: Type | None) -> bool:
    return isinstance(owner, OpaqueT) and isinstance(e, ast.Attribute) and e.attr not in owner.rules.fields


def variable(b: BodyBuilder, n: ast.Name) -> Local:
    return b.vars[b.prog.bindings.key(n)]


def var_place(b: BodyBuilder, n: ast.Name) -> Place:
    local = variable(b, n)
    return Place(local, (Deref(),)) if b.locals[local].ref else Place(local)


def local_named(b: BodyBuilder, e: ast.expr) -> Local | None:
    return b.vars.get(b.prog.bindings.key(e)) if isinstance(e, ast.Name) else None


def holding_of(b: BodyBuilder, e: ast.expr) -> Local | None:
    local = local_named(b, e)
    return None if local is None else b.holding.get(local)


def exception_ref(b: BodyBuilder, source: Local, at: ast.AST) -> Operand:
    ref = b.temp(EXCEPTION, b.locals[source].named_by, RefKind.SHARED)
    b.push(Assign(Place(ref), Ref(Place(source), RefKind.SHARED), span_of(at)))
    if isinstance(at, ast.Name) and local_named(b, at) in b.holding:
        b.push(Keep(ref, var_place(b, at), span_of(at)))
    return Copy(Place(ref))


def shown_operand(b: BodyBuilder, e: ast.expr, call: int | None = None) -> Operand:
    held = holding_of(b, e)
    return operand_of(b, e, call) if held is None else exception_ref(b, held, e)


def read_type(b: BodyBuilder, e: ast.expr) -> Type:
    return b.prog.value_reads.get(e) or b.prog.types[e]


def type_of(b: BodyBuilder, e: ast.expr) -> Type:
    return b.prog.wraps.get(e) or b.prog.boxes.get(e) or read_type(b, e)


def lender(b: BodyBuilder, e: ast.expr) -> ast.Call:
    e = e.value if isinstance(e, ast.Await) else e
    call = b.prog.rewrites[e].call if e in b.prog.rewrites else e
    assert isinstance(call, ast.Call)
    return call


def is_stored(b: BodyBuilder, e: ast.expr) -> bool:
    prog = b.prog
    made = e in prog.fresh_subscripts or e in prog.rewrites or e in prog.value_reads or type_named(e)
    made = made or e in prog.bound_values or e in prog.absent
    read = prog.value_reads.get(e.value) or prog.types.get(e.value) if isinstance(e, ast.Attribute) else None
    made = made or read == EXCEPTION or library_made(e, read)
    return isinstance(e, MEMBER) and not made and not enum_read(b, e)


def enum_read(b: BodyBuilder, e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and (e in b.prog.members or isinstance(type_of(b, e.value), EnumT))


def type_named(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and e.attr == "__name__"


def enclosed(b: BodyBuilder, e: ast.expr) -> bool:
    return e in b.prog.wraps or e in b.prog.boxes


def is_global(b: BodyBuilder, local: Local | None) -> bool:
    return local is not None and b.locals[local].kind is Kind.GLOBAL


def lendable(b: BodyBuilder, e: ast.expr) -> bool:
    return is_stored(b, e) or e in b.prog.lookups


def operand_of(b: BodyBuilder, e: ast.expr, call: int | None = None) -> Operand:
    use = b.prog.uses[e]
    t = type_of(b, e)
    view = b.prog.views.get(e)
    if view is not None:
        kind = RefKind.MUT if use is Mode.INOUT else RefKind.SHARED
        source = place_of(b, e) if use is Mode.INOUT and is_stored(b, e) else address(b, e)
        ref = b.temp(view, e, kind)
        b.push(Assign(Place(ref), Ref(source, kind, call, view), span_of(e)))
        return Copy(Place(ref))
    if use is Mode.INOUT:
        return b.ref_to(address(b, e), t, RefKind.MUT, call, span_of(e))
    if use is Mode.READ and not is_copy(t):
        ref = b.temp(t, e, RefKind.SHARED)
        borrow_into(b, e, ref, call)
        return Copy(Place(ref))
    return value_of(b, e)


def value_of(b: BodyBuilder, e: ast.expr) -> Operand:
    t = type_of(b, e)
    converted = e in b.prog.wraps or e in b.prog.value_reads
    if isinstance(e, ast.Constant) and not converted and e.value is not None:
        return Constant(e.value, t)
    tmp, depth = b.temp(t, e), len(b.scope)
    into(b, e, Place(tmp))
    if shallow_name(b, e):
        viewing(b, Place(tmp))
    release_since(b, depth, tmp, span_of(e))
    return moved(Place(tmp), t)


def slice_ends(b: BodyBuilder, part: ast.Slice) -> list[Operand]:
    lower = Constant(0, INT) if part.lower is None else value_of(b, part.lower)
    return [lower, Constant(INT_MAX, INT) if part.upper is None else value_of(b, part.upper)]


def slice_operands(b: BodyBuilder, part: ast.Slice) -> list[Operand]:
    given = (part.lower is not None) + 2 * (part.upper is not None)
    bounds = (part.lower, part.upper, part.step)
    defaults = (0, 0, 1)
    parts = [Constant(d, INT) if e is None else value_of(b, e) for e, d in zip(bounds, defaults, strict=True)]
    return [*parts, Constant(given, INT)]


def shallow_name(b: BodyBuilder, e: ast.expr) -> bool:
    local = local_named(b, e)
    return local is not None and b.locals[local].shallow


def viewing(b: BodyBuilder, dest: Place | None) -> None:
    if dest is not None and not dest.projection and b.locals[dest.local].kind is Kind.TEMP:
        b.locals[dest.local].kind = Kind.VIEW


def truth_of(b: BodyBuilder, e: ast.expr) -> Operand:
    if e in b.prog.truths:
        flag = b.temp(BOOL, e)
        rewritten(b, b.prog.truths[e], Place(flag))
        return Copy(Place(flag))
    if e not in b.prog.truthy:
        return value_of(b, e)
    flag = b.temp(BOOL, e)
    b.emit_call(Intrinsic.NONEMPTY, [operand_of(b, e)], Place(flag), None, span_of(e))
    return Copy(Place(flag))


def condition(b: BodyBuilder, s: ast.If | ast.While | ast.Assert) -> Operand:
    cond = truth_of(b, s.test)
    end_statement(b, s)
    return cond


def binds_late(e: ast.expr) -> bool:
    if isinstance(e, ast.UnaryOp):
        return isinstance(e.op, ast.Not) and binds_late(e.operand)
    later = e.values[1:] if isinstance(e, ast.BoolOp) else []
    return any(isinstance(n, ast.NamedExpr) for part in later for n in walk(part))


def ends_of(b: BodyBuilder, e: ast.expr) -> tuple[list[BlockId], list[BlockId]]:
    if isinstance(e, ast.UnaryOp) and binds_late(e):
        held, missed = ends_of(b, e.operand)
        return missed, held
    if isinstance(e, ast.BoolOp) and binds_late(e):
        return ends_of_parts(b, e)
    cond = truth_of(b, e)
    held_block, missed_block = b.new_block(), b.new_block()
    b.terminate(SwitchInt(cond, held_block, missed_block, span_of(e)))
    return [held_block], [missed_block]


def ends_of_parts(b: BodyBuilder, e: ast.BoolOp) -> tuple[list[BlockId], list[BlockId]]:
    decided: list[BlockId] = []
    both = isinstance(e.op, ast.And)
    for part in e.values:
        held, missed = ends_of(b, part)
        going, left = (held, missed) if both else (missed, held)
        decided += left
        b.current = b.jump_to_new(going)
    return ([b.current], decided) if both else (decided, [b.current])


def split(b: BodyBuilder, s: Split, held: Callable[[], None], missed: Callable[[], None]) -> None:
    whole = not isinstance(s, ast.IfExp)
    if not binds_late(s.test):
        cond = truth_of(b, s.test) if isinstance(s, ast.IfExp) else condition(b, s)
        b.diamond(cond, held, missed, span_of(s))
        return
    ends, scope, done = ends_of(b, s.test), b.scope, list[BlockId]()
    for blocks, arm in zip(ends, (held, missed), strict=True):
        b.current = b.jump_to_new(blocks)
        if whole:
            b.scope = [*scope]
            end_statement(b, s)
        arm()
        done.append(b.current)
    b.current = b.jump_to_new(done)


def branches(b: BodyBuilder, e: ast.IfExp, build_branch: Callable[[ast.expr], None]) -> None:
    split(b, e, lambda: build_branch(e.body), lambda: build_branch(e.orelse))


def ends_here(b: BodyBuilder, e: ast.expr) -> None:
    b.enter.give_none(b, e)
    b.dead_end()


def into(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    wrap = b.prog.wraps.get(e)
    if e in b.prog.value_reads and e not in b.given:
        into_value(b, e, dest) if wrap is None else into_wrapped(b, e, wrap, dest)
        return
    if isinstance(b.prog.types.get(e), NeverT):
        ends_here(b, e)
        return
    steps = [t for t in (wrap, *wrapping(wrap, b.prog.types[e]), b.prog.boxes.get(e)) if t is not None]
    convert_into(b, e, dest, steps)


def into_wrapped(b: BodyBuilder, e: ast.expr, wrap: OptT | UnionT, dest: Place) -> None:
    read = read_type(b, e)
    held = Place(b.temp(read, e))
    del b.prog.wraps[e]
    into_value(b, e, held)
    b.prog.wraps[e] = wrap
    b.push(Assign(dest, Use(wrapped_part(b, e, moved(held, read), read, wrap)), span_of(e)))


def into_value(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    if e in b.prog.json_calls:
        into_json(b, e, b.prog.json_calls[e], dest)
        return
    member = b.typed_temp(e)
    convert_into(b, e, Place(member), [])
    b.emit_call(Intrinsic.ENUM_VALUE, [Copy(Place(member))], dest, None, span_of(e))


def into_json(b: BodyBuilder, e: ast.expr, converter: Intrinsic | Extern | DerivedFn, dest: Place) -> None:
    wanted, use, call = b.prog.value_reads.pop(e), b.prog.uses[e], b.next_call()
    taken = e in b.prog.taken_in and not shallow_name(b, e)
    b.prog.uses[e] = Mode.OWN if taken or converter is Intrinsic.EXC_MADE else Mode.READ
    read = b.prog.types[e]
    if e in b.prog.opened:
        b.prog.types[e] = JSONV
    held = holding_of(b, e) if converter is Intrinsic.EXC_HELD else None
    source = converted_from(b, e, taken) if held is None else Place(held)
    if source is not None:
        t = b.prog.types[e] if held is None else EXCEPTION
        given = [b.ref_to(source, t, RefKind.SHARED, call, span_of(e))]
    else:
        given = [] if b.prog.types[e] == NONE else [operand_of(b, e, call)]
    b.prog.value_reads[e], b.prog.uses[e] = wanted, use
    b.prog.types[e] = read
    b.emit_call(converter, given, dest, call, span_of(e))


def converted_from(b: BodyBuilder, e: ast.expr, taken: bool) -> Place | None:
    if taken:
        return temp_place(b, e)
    return address(b, e).project(Downcast(JSONV)) if e in b.prog.opened and is_stored(b, e) else None


def convert_into(b: BodyBuilder, e: ast.expr, dest: Place, steps: list[OptT | UnionT | DynT]) -> None:
    if not steps and e in b.given:
        b.push(Assign(dest, Use(moved(b.given[e], read_type(b, e))), span_of(e)))
        return
    if not steps and e in b.prog.absent:
        write_none(b, e, dest, b.prog.types[e], span_of(e))
        return
    if not steps and e in b.prog.lookups and b.locals[dest.local].ref is None:
        b.push(Assign(dest, Use(Move(address(b, e), span_of(e), e)), span_of(e)))
        return
    if not steps and e in b.prog.rewrites:
        rewritten(b, b.prog.rewrites[e], dest)
        return
    if not steps and e in b.prog.bound_values:
        b.enter.expression(b, b.prog.bound_values[e], dest)
        return
    if not steps:
        b.enter.expression(b, e, dest)
        return
    outer, *rest = steps
    inner_type = rest[0] if rest else b.prog.types[e]
    inner = b.temp(inner_type, e)
    convert_into(b, e, Place(inner), rest)
    b.push(Assign(dest, Aggregate(outer, (moved(Place(inner), inner_type),)), span_of(e)))


def rewritten(b: BodyBuilder, rewrite: Rewrite, dest: Place) -> None:
    for part in rewrite.before:
        b.enter.assign_value(b, part.target, part.value)
    call, where = rewrite.call, span_of(rewrite.call)
    result = dest
    if rewrite.negate or rewrite.nonzero:
        result = Place(b.temp(b.prog.types[call], call))
    b.enter.expression(b, call, result)
    if rewrite.length:
        counted = BinaryOp("GtE", Copy(result), Constant(0, INT), call.lineno)
        b.assert_holds(counted, call, "__len__() should return >= 0", where, "ValueError")
    if rewrite.nonzero:
        b.push(Assign(dest, BinaryOp("NotEq", Copy(result), Constant(0, INT), call.lineno), where))
    if rewrite.negate:
        b.push(Assign(dest, UnaryOp("Not", Copy(result), call.lineno), where))


def wrapped_part(b: BodyBuilder, at: ast.expr, part: Operand, t: Type, wrap: OptT | UnionT) -> Operand:
    for outer in reversed([wrap, *wrapping(wrap, t)]):
        inner = b.temp(outer, at)
        b.push(Assign(Place(inner), Aggregate(outer, (part,)), span_of(at)))
        part = moved(Place(inner), outer)
    return part


def lent_kind(b: BodyBuilder, held: Place) -> RefKind:
    return b.locals[held.local].ref or RefKind.SHARED


def borrow(b: BodyBuilder, value: ast.expr, held: Place, where: Span) -> None:
    if isinstance(value, ast.IfExp):
        branches(b, value, lambda branch: borrow(b, branch, held, where))
    elif isinstance(b.prog.types.get(value), NeverT):
        ends_here(b, value)
    elif is_none(value) or value in b.prog.absent:
        write_none(b, value, held, b.locals[held.local].ty, where)
    elif b.prog.uses.get(value) is Mode.OWN:
        b.push(Assign(held, Ref(Place(hold_new(b, value, where)), lent_kind(b, held)), where))
    else:
        borrow_stored(b, value, held, where)


def write_none(b: BodyBuilder, e: ast.expr, dest: Place, t: Type, where: Span) -> None:
    if e in b.prog.absent:
        still = UnaryOp("Not", Copy(place_of(b, e).project(Field("has"))), where.line)
        b.assert_holds(still, "the value held", CHANGED_KIND, where, "RuntimeError")
    b.push(Assign(dest, Aggregate(t, ()), where))


def call_lender(b: BodyBuilder, call: ast.expr, held: Place, where: Span) -> None:
    named, made = b.locals[held.local], len(b.locals)
    if named.name is None:
        b.enter.expression(b, call, held)
        return
    b.locals.append(replace(named, kind=Kind.TEMP, origin=call, name=None))
    b.enter.expression(b, call, Place(made))
    b.push(Assign(held, Ref(Place(made, (Deref(),)), lent_kind(b, held)), where))


def borrow_stored(b: BodyBuilder, value: ast.expr, held: Place, where: Span) -> None:
    if value not in b.prog.lookups:
        b.push(Assign(held, Ref(place_of(b, value), lent_kind(b, held)), where))
    elif isinstance(value, ast.Await):
        call_lender(b, value, held, where)
    elif defaulted_get(value, b.prog.calls):
        lookup_default(b, value, held, where)
    elif isinstance(b.prog.calls[lender(b, value)], FnDef):
        call_lender(b, lender(b, value), held, where)
    elif isinstance(table_of(b, value).value, OptT):
        lookup_optional(b, value, held, where)
    else:
        look_up(b, value, held, where)


def table_of(b: BodyBuilder, e: ast.expr) -> DictT:
    call = method_call(e)
    assert call is not None
    table = type_of(b, call[1].value)
    assert isinstance(table, DictT)
    return table


def lookup_optional(b: BodyBuilder, e: ast.expr, held: Place, where: Span) -> None:
    kind = lent_kind(b, held)
    found = looked_up(b, e, kind)
    look_up(b, e, Place(found), where)
    stored = Place(found, (Deref(),))
    b.diamond(
        Copy(stored.project(Field("has"))),
        lambda: b.push(Assign(held, Ref(stored.project(Field("val")), kind), where)),
        lambda: b.push(Assign(held, Aggregate(b.locals[held.local].ty, ()), where)),
        where,
    )


def looked_up(b: BodyBuilder, e: ast.expr, kind: RefKind) -> Local:
    b.locals.append(LocalDecl(OptT(type_of(b, e)), Kind.TEMP, e, None, kind, True))
    return len(b.locals) - 1


def hold_new(b: BodyBuilder, value: ast.expr, where: Span) -> Local:
    t, depth = type_of(b, value), len(b.scope)
    hidden, made = b.temp(t, value), b.temp(t, value)
    into(b, value, Place(made))
    release_since(b, depth, made, where)
    b.overwrite(Place(hidden), moved(Place(made), t), t, where)
    b.behind.add(hidden)
    return hidden


def lookup_default(b: BodyBuilder, e: ast.Call, held: Place, where: Span) -> None:
    default, kind = e.args[1], lent_kind(b, held)
    found = looked_up(b, e, kind)
    early = look_up(b, e, Place(found), where, b.prog.uses[default] is Mode.OWN and impure(default))
    stored = Place(found, (Deref(),))

    def stored_arm() -> None:
        b.push(Assign(held, Ref(stored.project(Field("val")), kind), where))

    def default_arm() -> None:
        if early is None:
            borrow(b, default, held, where)
        else:
            b.push(Assign(held, Ref(Place(early), kind), where))

    b.diamond(Copy(stored.project(Field("has"))), stored_arm, default_arm, where)


def look_up(b: BodyBuilder, e: ast.expr, held: Place, where: Span, early: bool = False) -> Local | None:
    call = method_call(e)
    assert call is not None
    source, args = call[1].value, call[0].args
    base = address(b, source)
    guard = waiting(b, source, base, where) if early or impure(args[0]) else None
    key = operand_of(b, args[0])
    made = hold_new(b, args[1], where) if early else None
    if guard is not None:
        b.push(guard)
    b.push(Assign(held, Lookup(base, key, lent_kind(b, held)), where))
    return made


def held_ref(b: BodyBuilder, e: ast.expr) -> Local:
    held = b.temp(type_of(b, e), e, RefKind.SHARED)
    borrow_into(b, e, held, None)
    return held


def borrow_into(b: BodyBuilder, e: ast.expr, ref: Local, call: int | None) -> None:
    if isinstance(e, ast.IfExp):
        branches(b, e, lambda branch: borrow_into(b, branch, ref, call))
        return
    if isinstance(b.prog.types.get(e), NeverT):
        ends_here(b, e)
        return
    source = standing(b, e)
    b.push(Assign(Place(ref), Ref(source, RefKind.SHARED, call, b.prog.views.get(e)), span_of(e)))


def place_of(b: BodyBuilder, e: ast.expr) -> Place:
    if isinstance(e, ast.NamedExpr):
        b.enter.assign_value(b, e.target, e.value)
        return place_of(b, e.target)
    if isinstance(e, ast.Name) or e in b.prog.lookups:
        return narrowed_place(b, e, var_place(b, e)) if isinstance(e, ast.Name) else address(b, e)
    assert isinstance(e, ast.Attribute | ast.Subscript)
    hold_twins(b, e)
    base = address(b, e.value)
    if isinstance(e, ast.Attribute):
        index = b.prog.tuple_indexes.get(e)
        return narrowed_place(b, e, base.project(Field(e.attr if index is None else str(index))))
    d = b.prog.types[e.value]
    if isinstance(d, TupleT):
        return narrowed_place(b, e, base.project(Field(str(b.prog.tuple_indexes[e]))))
    index = b.temp(INT, e.slice)
    b.locals[index].element = e
    if isinstance(d, DictT | SetT):
        return slot_place(b, e, base, d, index)
    if isinstance(e.value, ast.Subscript) and isinstance(b.prog.types[e.value.value], ListT):
        for items, at in indexed(base)[-1:]:
            check_bounds(b, items, at)
    items = guarded(b, e, base)
    into(b, e.slice, Place(index))
    length = length_of_place(b, items, span_of(e))
    b.push(Assign(Place(index), BinaryOp("IndexFrom", Copy(Place(index)), length, e.lineno), span_of(e)))
    return base.project(Index(index, e.lineno))


def narrowed_place(b: BodyBuilder, e: ast.Name | ast.Attribute | ast.Subscript, place: Place) -> Place:
    declared = b.prog.unwrapped.get(e)
    if declared is None:
        return place
    t, caught = b.prog.types[e], holding_of(b, e)
    if caught is not None and t != declared and isinstance(t, ClassT):
        return Place(caught, (Downcast(t),))
    if isinstance(declared, OptT):
        place, declared = place.project(Field("val")), declared.inner
    if isinstance(declared, UnionT) and t in declared.members:
        place, declared = place.project(Field(f"m{declared.members.index(t)}")), t
    return place if t == declared or not isinstance(t, ClassT | DynT) else place.project(Downcast(t))


def slot_place(b: BodyBuilder, e: ast.Subscript, base: Place, d: DictT | SetT, index: Local) -> Place:
    entered = e in b.prog.entered
    call, args = keyed_call(b, e, base, RefKind.MUT if entered else RefKind.SHARED, span_of(e))
    valued = isinstance(d, DictT) and e.slice not in b.prog.keyed
    indexed_by = Intrinsic.DICT_INDEX if valued else Intrinsic.NTH
    b.emit_call(Intrinsic.SETDEFAULT if entered else indexed_by, args, Place(index), call, span_of(e))
    return base.project(Field("vals" if valued else "keys")).project(Index(index, e.lineno, checked=False))


def address(b: BodyBuilder, e: ast.expr) -> Place:
    if e in b.given:
        wrapped = enclosed(b, e) and not is_stored(b, e)
        return temp_place(b, e) if wrapped else b.given[e]
    if e in b.prog.lookups and e not in b.prog.value_reads:
        t, held = type_of(b, e), len(b.locals)
        b.locals.append(LocalDecl(t, Kind.TEMP, e, None, RefKind.SHARED, lent_empty(t)))
        borrow_stored(b, e, Place(held), span_of(e))
        return Place(held, (Deref(),))
    chosen = b.prog.rewrites[e].call if e in b.prog.rewrites and not enclosed(b, e) else e
    lent = b.prog.uses.get(chosen) is not Mode.OWN
    if isinstance(chosen, ast.IfExp) and lent and not is_copy(type_of(b, e)):
        return Place(held_ref(b, chosen), (Deref(),))
    if chosen is not e and is_stored(b, chosen) and not is_copy(type_of(b, e)):
        return place_of(b, chosen)
    widened = e in b.prog.wraps and is_copy(b.prog.types[e])
    return place_of(b, e) if is_stored(b, e) and not widened else temp_place(b, e)


def temp_place(b: BodyBuilder, e: ast.expr) -> Place:
    absent = is_none(e) and isinstance(type_of(b, e), OptT)
    tmp, depth = b.temp(type_of(b, e), e, kind=Kind.ABSENT if absent else Kind.TEMP), len(b.scope)
    into(b, e, Place(tmp))
    return Place(tmp) if is_none(e) else made_since(b, depth, tmp, span_of(e))


def standing(b: BodyBuilder, e: ast.expr) -> Place:
    depth = len(b.scope)
    place, t = address(b, e), b.prog.types[e]
    return place_of_copy(b, e, place, t, depth) if outlives_owner(b, place, t) else place


def place_of_copy(b: BodyBuilder, e: ast.expr, place: Place, t: Type, depth: int) -> Place:
    made = b.temp(t, e)
    copy_out(b, place, t, Place(made), span_of(e))
    return made_since(b, depth, made, span_of(e))


def value_place(b: BodyBuilder, e: ast.expr, t: Type) -> Place:
    if is_copy(t) or not is_stored(b, e):
        return temp_place(b, e)
    depth = len(b.scope)
    return place_of_copy(b, e, address(b, e), t, depth)


def outlives_owner(b: BodyBuilder, place: Place, t: Type) -> bool:
    owned = place.projection and place.local in b.scope and not is_copy(t)
    if not owned or not ends_with_code(b, b.locals[place.local].ty):
        return False
    return immutable(t) or (isinstance(t, ListT | SetT | DictT) and all(map(immutable, components(t))))


def copy_out(b: BodyBuilder, place: Place, t: Type, dest: Place, where: Span) -> None:
    b.emit_call(Intrinsic.COPY, [b.ref_to(place, t, RefKind.SHARED, None, where)], dest, None, where)


def detached(b: BodyBuilder, e: ast.expr, where: Span) -> Operand:
    t = type_of(b, e)
    tmp = b.temp(t, e)
    b.emit_call(Intrinsic.COPY, [operand_of(b, e)], Place(tmp), None, where)
    b.scope.append(tmp)
    return b.ref_to(Place(tmp), t, RefKind.SHARED, None, where)


def guarded(b: BodyBuilder, e: ast.Subscript, base: Place) -> Place:
    guard = found_by(b, e.value, base, e.slice, span_of(e))
    return base if guard is None else guard.place


def found_by(b: BodyBuilder, source: ast.expr, base: Place, key: ast.expr, where: Span) -> Keep | None:
    named = isinstance(source, ast.Name) and reaches_name(b, source, key)
    if not impure(key) or not (named or isinstance(source, ast.Attribute | ast.Subscript)):
        return None
    return waiting(b, source, base, where)


def keyed_call(b: BodyBuilder, e: ast.Subscript, table: Place, kind: RefKind, where: Span) -> tuple[int, list[Operand]]:
    call, t = b.next_call(), b.prog.types[e.value]
    parts = e.slice.elts if e in b.prog.entered and isinstance(e.slice, ast.Tuple) else [e.slice]
    guard = found_by(b, e.value, table, e.slice, where)
    if guard is None:
        return call, [b.ref_to(table, t, kind, call, where), *(operand_of(b, part, call) for part in parts)]
    keys = [operand_of(b, part, call) for part in parts]
    b.push(guard)
    return call, [b.ref_to(table, t, kind, call, where), *keys]


def waiting_on(b: BodyBuilder, e: ast.expr) -> Keep:
    return waiting(b, e, place_of(b, e), span_of(e))


def waiting(b: BodyBuilder, source: ast.expr, base: Place, where: Span) -> Keep:
    stored = any(isinstance(step, Index) for step in base.projection)
    guard = b.temp(b.prog.types[source], source, RefKind.SHARED, Kind.INDEXED if stored else Kind.NAMED)
    b.push(Assign(Place(guard), Ref(base, RefKind.SHARED), where))
    return Keep(guard, Place(guard, (Deref(),)), where)


def guard_of(b: BodyBuilder, e: ast.expr | None, value: ast.expr) -> Keep | None:
    named = named_part(b, e, value) if e is not None and impure(value) else None
    return None if named is None else waiting_on(b, named)


def named_part(b: BodyBuilder, e: ast.expr, value: ast.expr) -> ast.expr | None:
    found: ast.expr | None = None
    for part in access_path(e):
        if not isinstance(part, ast.Name | ast.Attribute) or not is_stored(b, part) or part in b.prog.lookups:
            break
        found = part
    return None if isinstance(found, ast.Name) and not reaches_name(b, found, value) else found


def reaches_name(b: BodyBuilder, name: ast.Name, value: ast.expr) -> bool:
    local = variable(b, name)
    return b.locals[local].kind is Kind.GLOBAL or rebinds(b, local, value)


def rebinds(b: BodyBuilder, local: Local, value: ast.expr) -> bool:
    changed = [
        n.target if isinstance(n, ast.NamedExpr) else n
        for n in walk(value)
        if isinstance(n, ast.NamedExpr) or (isinstance(n, ast.Name) and b.prog.uses.get(n) is Mode.INOUT)
    ]
    return any(local_named(b, n) == local for n in changed)


def steadied(b: BodyBuilder, place: Place, e: ast.expr, kind: RefKind = RefKind.MUT) -> Place:
    if not any(isinstance(step, Index) for step in place.projection):
        return place
    held = Place(b.temp(b.prog.types[e], e, kind, Kind.UPDATE if kind is RefKind.MUT else Kind.TEMP))
    b.push(Assign(held, Ref(place, kind, b.next_call()), span_of(e)))
    return held.project(Deref())


def hold_twins(b: BodyBuilder, e: ast.expr) -> None:
    once = b.prog.once.get(e)
    if once is not None:
        hold_objects(b, once)


def hold_objects(b: BodyBuilder, once: Once) -> None:
    kind = RefKind.MUT if once.changed else RefKind.SHARED
    for same in once.objects:
        forget(b, same)
        held = steadied(b, address(b, same[0]), same[0], kind)
        if once.changed and same[0] in b.prog.lookups:
            b.locals[held.local].kind = Kind.UPDATE
        b.given.update(dict.fromkeys(same, held))


def forget(b: BodyBuilder, same: Iterable[ast.expr]) -> None:
    for e in same:
        b.given.pop(e, None)


def work_out_first(b: BodyBuilder, e: ast.expr) -> None:
    forget(b, [e])
    b.given[e] = worked_out(b, e)


def settle(b: BodyBuilder, target: ast.expr, value: ast.expr, once: Once) -> None:
    forget(b, [value, *(e for same in (*once.objects, *once.keys) for e in same)])
    guard = guard_of(b, owner_of(target), value)
    hold_objects(b, once)
    for same in once.keys:
        waits = guard_of(b, owner_of(target), same[0])
        b.given.update(dict.fromkeys(same, settled(b, same[0], value)))
        if waits is not None:
            b.push(waits)
    if guard is not None:
        b.given[value] = worked_out(b, value)
        b.push(guard)


def settled(b: BodyBuilder, key: ast.expr, value: ast.expr) -> Place:
    t = read_type(b, key)
    if is_copy(t) or not lendable(b, key):
        return worked_out(b, key)
    if isinstance(key, ast.Name) and rebinds(b, variable(b, key), value):
        copied = detached(b, key, span_of(key))
        assert isinstance(copied, Copy)
        return copied.place.project(Deref())
    held = Place(b.temp(t, key, RefKind.SHARED))
    b.push(Assign(held, Ref(address(b, key), RefKind.SHARED), span_of(key)))
    return held.project(Deref())


def worked_out(b: BodyBuilder, e: ast.expr) -> Place:
    tmp, depth = b.temp(read_type(b, e), e), len(b.scope)
    if e in b.prog.value_reads:
        into_value(b, e, Place(tmp))
    else:
        convert_into(b, e, Place(tmp), [])
    return made_since(b, depth, tmp, span_of(e))
