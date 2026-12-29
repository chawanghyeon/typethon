import ast
from collections.abc import Callable, Sequence
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.function_names import UNFINISHED
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.key_calls import KEY_OPERATORS, key_sides
from typethon.middle.program import SET_OPERATORS, Inline
from typethon.middle.special import reached_types, recurses, runs_user_code
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    NONE,
    STR,
    TEXTS,
    ClassT,
    DictT,
    DynT,
    ListT,
    Mode,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    class_name,
    is_copy,
    parts_of,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    BinaryOp,
    BlockId,
    Constant,
    Copy,
    Field,
    Fits,
    Goto,
    Operand,
    Place,
    RefKind,
    SwitchInt,
    UnaryOp,
    Use,
)
from typethon.mir.build_assign import assign_value
from typethon.mir.build_checks import guard_int, op_name
from typethon.mir.build_displays import aggregate, gathered
from typethon.mir.build_order import in_order
from typethon.mir.build_places import (
    address,
    borrow_into,
    branches,
    concatenation,
    copy_out,
    enum_read,
    hold_twins,
    holding_of,
    into,
    library_binary,
    narrowed_place,
    operand_of,
    outlives_owner,
    place_of,
    read_type,
    slice_ends,
    slice_operands,
    truth_of,
    type_named,
    type_of,
    value_of,
    viewing,
)
from typethon.mir.build_raises import EXCEPTION_ATTRIBUTES
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.expressions import compares_identity, is_none, named

IDENTITY = {"Is": "Eq", "IsNot": "NotEq"}
Side = tuple[Operand, Type]


def operator_target(op: ast.operator, left: Type, right: Type) -> Intrinsic | Inline | None:
    if isinstance(left, SetT):
        return SET_OPERATORS[type(op)][0]
    library = library_binary(op, left, right)
    if library is not None:
        return library
    joins = isinstance(op, ast.Add) and (left in TEXTS or isinstance(left, ListT | TupleT))
    return concatenation(left) if joins else None


def library_unary(op: ast.unaryop, t: Type) -> Inline | None:
    step = t.rules.unary(op) if isinstance(t, OpaqueT) else None
    return None if step is None else Inline(step[1])


def library_order(name: str, t: Type) -> Inline | None:
    c = t.rules.fallible.get(name) if isinstance(t, OpaqueT) else None
    return None if c is None else Inline(c)


def into_Constant(b: BodyBuilder, e: ast.Constant, dest: Place) -> None:
    t = b.prog.types[e]
    if e.value is None:
        b.push(Assign(dest, Aggregate(t, ()), span_of(e)))
        return
    b.push(Assign(dest, Use(Constant(e.value, t)), span_of(e)))


def into_NamedExpr(b: BodyBuilder, e: ast.NamedExpr, dest: Place) -> None:
    assign_value(b, e.target, e.value)
    into_Name(b, e.target, dest)


def into_Name(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    place, t = place_of(b, e), b.prog.types[e]
    if outlives_owner(b, place, t):
        copy_out(b, place, t, dest, span_of(e))
        return
    op = moved(place, t, e)
    b.push(Assign(dest, Use(op), span_of(e)))


def type_name_into(b: BodyBuilder, e: ast.Attribute, dest: Place) -> None:
    assert isinstance(e.value, ast.Call)
    arg = e.value.args[0]
    if b.prog.types[arg] == NONE:
        b.push(Assign(dest, Use(Constant("NoneType", STR)), span_of(e)))
        return
    held = holding_of(b, arg)
    if held is not None:
        name_of(b, Place(held), EXCEPTION, dest, span_of(e))
        return
    place = Place(0) if named(arg, (UNFINISHED,)) else address(b, arg)
    name_of(b, place, b.prog.types[arg], dest, span_of(e))


def name_of(b: BodyBuilder, place: Place, t: Type, dest: Place, where: Span) -> None:
    if isinstance(t, OptT):
        has, none = Copy(place.project(Field("has"))), Constant("NoneType", STR)
        held = partial(name_of, b, place.project(Field("val")), t.inner, dest, where)
        b.diamond(has, held, lambda: b.push(Assign(dest, Use(none), where)), where)
    elif isinstance(t, UnionT):
        member_name(b, place, list(enumerate(t.members)), dest, where)
    elif isinstance(t, DynT) or t == EXCEPTION:
        name = Intrinsic.CLASS_NAME if isinstance(t, DynT) else Intrinsic.EXCEPTION_NAME
        b.emit_call(name, [b.ref_to(place, t, RefKind.SHARED, None, where)], dest, None, where)
    else:
        shown = (b.prog.shown_as.get(t.name) if isinstance(t, ClassT) else None) or class_name(t)
        shown = b.prog.class_names.get(shown, shown)
        b.push(Assign(dest, Use(Constant(shown, STR)), where))


def member_name(b: BodyBuilder, place: Place, members: list[tuple[int, Type]], dest: Place, where: Span) -> None:
    (i, t), *others = members
    held = partial(name_of, b, place.project(Field(f"m{i}")), t, dest, where)
    if not others:
        held()
        return
    is_member = b.temp(BOOL, "the member held")
    tag = BinaryOp("Eq", Copy(place.project(Field("tag"))), Constant(i, INT), where.line)
    b.push(Assign(Place(is_member), tag, where))
    b.diamond(Copy(Place(is_member)), held, partial(member_name, b, place, others, dest, where), where)


def into_Attribute(b: BodyBuilder, e: ast.Attribute, dest: Place) -> None:
    if type_named(e):
        type_name_into(b, e, dest)
    elif e in b.prog.members:
        b.push(Assign(dest, Use(Constant(b.prog.members[e], b.prog.types[e])), span_of(e)))
    elif enum_read(b, e):
        read = Intrinsic.ENUM_NAME if e.attr == "name" else Intrinsic.ENUM_VALUE
        b.emit_call(read, [operand_of(b, e.value)], dest, None, span_of(e))
    elif isinstance(held := type_of(b, e.value), OpaqueT) and e.attr not in held.rules.fields:
        b.emit_call(Inline(held.rules.attributes[e.attr][1]), [operand_of(b, e.value)], dest, None, span_of(e))
    elif type_of(b, e.value) == EXCEPTION:
        exception_part(b, e, dest)
    else:
        into_Name(b, e, dest)


def exception_part(b: BodyBuilder, e: ast.Attribute, dest: Place) -> None:
    declared = b.prog.unwrapped.get(e)
    held = dest if declared is None else Place(b.temp(declared, e))
    b.emit_call(EXCEPTION_ATTRIBUTES[e.attr], [operand_of(b, e.value)], held, None, span_of(e))
    if declared is not None and is_copy(b.prog.types[e]):
        b.push(Assign(dest, Use(Copy(narrowed_place(b, e, held))), span_of(e)))
    elif declared is not None:
        copy_out(b, narrowed_place(b, e, held), b.prog.types[e], dest, span_of(e))


def into_Subscript(b: BodyBuilder, e: ast.Subscript, dest: Place) -> None:
    if e in b.prog.tuple_slices:
        tuple_slice_into(b, e, dest)
        return
    if e not in b.prog.fresh_subscripts:
        into_Name(b, e, dest)
        return
    if isinstance(e.slice, ast.Slice) and e in b.prog.lent_items:
        lent_slice_into(b, e, dest)
        return
    hold_twins(b, e)
    call = b.next_call()
    if isinstance(e.slice, ast.Slice) and e in b.prog.taken_slices:
        kept = e in b.prog.recut
        source = operand_of(b, e.value, call) if kept else value_of(b, e.value)
        name = Intrinsic.LIST_SLICE_OUT if kept else Intrinsic.LIST_SLICE_TAKE
        b.emit_call(name, [source, *slice_operands(b, e.slice)], dest, call, span_of(e))
        return
    t = b.prog.types[e.value]
    seq = b.temp(t, e.value, RefKind.SHARED)
    borrow_into(b, e.value, seq, call)
    part = e.slice
    if isinstance(part, ast.Slice) and part.step is not None:
        name = Intrinsic.STR_STEP if t in TEXTS else Intrinsic.LIST_STEP
        b.emit_call(name, [Copy(Place(seq)), *slice_operands(b, part)], dest, call, span_of(e))
    elif isinstance(part, ast.Slice):
        name = Intrinsic.STR_SLICE if t in TEXTS else Intrinsic.LIST_SLICE
        b.emit_call(name, [Copy(Place(seq)), *slice_ends(b, part)], dest, call, span_of(e))
    else:
        b.emit_call(Intrinsic.STR_INDEX, [Copy(Place(seq)), value_of(b, part)], dest, call, span_of(e))


def lent_slice_into(b: BodyBuilder, e: ast.Subscript, dest: Place) -> None:
    part, where, call = e.slice, span_of(e), b.next_call()
    assert isinstance(part, ast.Slice)
    if e.value in b.prog.comprehensions or e.value in b.prog.lent_items:
        source, name = value_of(b, e.value), Intrinsic.LIST_VIEW_TAKE
    else:
        seq = b.temp(b.prog.types[e.value], e.value, RefKind.SHARED)
        borrow_into(b, e.value, seq, call)
        source, name = Copy(Place(seq)), Intrinsic.LIST_VIEW
    b.emit_call(name, [source, *slice_ends(b, part)], dest, call, where)
    viewing(b, dest)


def tuple_slice_into(b: BodyBuilder, e: ast.Subscript, dest: Place) -> None:
    whole = address(b, e.value)
    t = b.prog.types[e.value]
    parts, kept = parts_of(t), b.prog.tuple_slices[e]
    aggregate(b, e, [moved(whole.project(Field(str(i))), parts[i], e) for i in kept], dest)


def into_BinOp(b: BodyBuilder, e: ast.BinOp, dest: Place) -> None:
    if gathered(b, e, dest):
        return
    sides = key_sides(e, b.prog.calls)
    left, right = in_order(b, sides, operand_of)
    if sides != [e.left, e.right]:
        b.emit_call(KEY_OPERATORS[type(e.op)], [left, right], dest, None, span_of(e))
        return
    types = (read_type(b, e.left), read_type(b, e.right))
    target = operator_target(e.op, *types)
    if isinstance(types[0], DictT):
        target = Intrinsic.DICT_MERGE if b.prog.uses[e.left] is Mode.OWN else Intrinsic.DICT_UNION
    if target is not None:
        b.emit_call(target, [left, right], dest, None, span_of(e))
    elif isinstance(e.op, ast.Mult) and any(t in TEXTS or isinstance(t, ListT) for t in types):
        seq_first = types[1] == INT
        b.emit_call(Intrinsic.REPEAT, [left, right] if seq_first else [right, left], dest, None, span_of(e))
    else:
        if types == (INT, INT) and isinstance(e.op, ast.Pow) and b.prog.types[e] == FLOAT:
            base = b.temp(FLOAT, e.left)
            b.emit_call(Intrinsic.FLOAT, [left], Place(base), None, span_of(e))
            left = Copy(Place(base))
        elif types == (INT, INT):
            guard_int(b, op_name(e.op), (left, right), e, span_of(e))
        b.push(Assign(dest, BinaryOp(op_name(e.op), left, right, e.lineno), span_of(e)))


def into_Compare(b: BodyBuilder, e: ast.Compare, dest: Place) -> None:
    if compares_identity(e) and is_none(e.comparators[0]):
        base = address(b, e.left)
        has = Copy(base.project(Field("has")))
        rv = Use(has) if isinstance(e.ops[0], ast.IsNot) else UnaryOp("Not", has)
        b.push(Assign(dest, rv, span_of(e)))
        return
    left, *made = in_order(b, [e.left, e.comparators[0]], operand_of, after=e.comparators[1:])
    previous = [(left, read_type(b, e.left))]

    def link(op: ast.cmpop, part: ast.expr, after: list[ast.expr]) -> Callable[[], None]:
        def run() -> None:
            right = made.pop() if made else in_order(b, [part], operand_of, after=after)[0]
            name = IDENTITY.get(op_name(op), op_name(op))
            sides = (previous[0], (right, read_type(b, part)))
            compare_into(b, name, sides, dest, e)
            previous[0] = sides[1]

        return run

    given = enumerate(zip(e.ops, e.comparators, strict=True), 1)
    links = [link(op, part, e.comparators[k:]) for k, (op, part) in given]
    short_circuit(b, links, dest, True, span_of(e))


def short_circuit(
    b: BodyBuilder, parts: Sequence[Callable[[], None]], dest: Place, continue_when: bool, where: Span
) -> None:
    parts[0]()
    heads: list[tuple[BlockId, BlockId]] = []
    for part in parts[1:]:
        head = b.current
        b.current = b.new_block()
        heads.append((head, b.current))
        part()
    last = b.current
    end = b.new_block()
    for head, nxt in heads:
        then, orelse = (nxt, end) if continue_when else (end, nxt)
        b.blocks[head].terminator = SwitchInt(Copy(dest), then, orelse, where)
    b.blocks[last].terminator = Goto(end)
    b.current = end


ORDERS = {
    "Lt": Intrinsic.VALUE_LT,
    "LtE": Intrinsic.VALUE_LE,
    "Gt": Intrinsic.VALUE_GT,
    "GtE": Intrinsic.VALUE_GE,
}


def equality_raises(b: BodyBuilder, left: Type, right: Type) -> bool:
    if runs_user_code(b.prog.funcs, b.prog.classes, right, ("__eq__",)):
        return True
    return left == right and recurses(b.prog.classes, right)


def compare_into(b: BodyBuilder, name: str, sides: tuple[Side, Side], dest: Place, e: ast.Compare) -> None:
    (left, left_type), (right, right_type) = sides
    where = span_of(e)
    library = library_order(name, right_type)
    if library is not None:
        b.emit_call(library, [left, right], dest, None, where)
        return
    if name in ("Eq", "NotEq") and equality_raises(b, left_type, right_type):
        equal = Place(b.temp(BOOL, e))
        b.emit_call(Intrinsic.VALUE_EQ, [left, right], equal, None, where)
        b.push(Assign(dest, Use(Copy(equal)) if name == "Eq" else UnaryOp("Not", Copy(equal), e.lineno), where))
        return
    if name in ORDERS and any(isinstance(part, ClassT) for part in reached_types(b.prog.classes, right_type)):
        b.emit_call(ORDERS[name], [left, right], dest, None, where)
        return
    if name in ("In", "NotIn") and (left_type, right_type) == (INT, BYTES):
        b.assert_holds(Fits("Byte", (left,)), e, "byte must be in range(0, 256)", where, "ValueError")
    b.push(Assign(dest, BinaryOp(name, left, right, e.lineno), where))


def into_UnaryOp(b: BodyBuilder, e: ast.UnaryOp, dest: Place) -> None:
    operand = truth_of(b, e.operand) if isinstance(e.op, ast.Not) else operand_of(b, e.operand)
    library = library_unary(e.op, b.prog.types[e.operand])
    if library is not None:
        b.emit_call(library, [operand], dest, None, span_of(e))
        return
    if b.prog.types[e.operand] == INT:
        guard_int(b, op_name(e.op), (operand,), e, span_of(e))
    b.push(Assign(dest, UnaryOp(op_name(e.op), operand, e.lineno), span_of(e)))


def truth_into(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    if e in b.prog.truthy or e in b.prog.truths:
        b.push(Assign(dest, Use(truth_of(b, e)), span_of(e)))
    else:
        into(b, e, dest)


def into_BoolOp(b: BodyBuilder, e: ast.BoolOp, dest: Place) -> None:
    parts = [partial(truth_into, b, v, dest) for v in e.values]
    short_circuit(b, parts, dest, isinstance(e.op, ast.And), span_of(e))


def into_IfExp(b: BodyBuilder, e: ast.IfExp, dest: Place) -> None:
    branches(b, e, lambda branch: into(b, branch, dest))
