import ast
import sys
from dataclasses import replace

from typethon.diagnostics.errors import Span
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import BOOL, INT, ListT, Type, VarTupleT, immutable
from typethon.mir.body import (
    Assign,
    BinaryOp,
    Constant,
    Copy,
    Fits,
    Index,
    Len,
    Local,
    Operand,
    Place,
    RefKind,
    Statement,
    Terminator,
    Use,
    indexed,
    node_places,
    projected,
    replaced,
)
from typethon.mir.build_state import BodyBuilder, moved
from typethon.syntax.statements import unpacks_iterator

ZERO_DIVISION = (
    dict.fromkeys(("FloorDiv", "Mod", "Div"), "division by zero")
    if sys.version_info >= (3, 14)
    else {"FloorDiv": "integer division or modulo by zero", "Mod": "integer modulo by zero", "Div": "division by zero"}
)
NONNEGATIVE = {
    "LShift": "negative shift count",
    "RShift": "negative shift count",
    "Pow": "an int to a negative power is a float; convert the base with float()",
}
OVERFLOWING = ("Add", "Sub", "Mult", "FloorDiv", "LShift", "USub", "Pow")
TOO_BIG = "integer result does not fit in 64 bits"


def op_name(op: ast.AST) -> str:
    return type(op).__name__


def length_of_place(b: BodyBuilder, items: Place, where: Span) -> Operand:
    held = b.locals[items.local]
    length = b.temp(INT, lambda: f"len({held.text})")
    b.push(Assign(Place(length), Len(items), where))
    return Copy(Place(length))


def check_count(b: BodyBuilder, items: Place, t: Type, targets: list[ast.expr], where: Span) -> None:
    given = b.ref_to(items, t, RefKind.SHARED, None, where)
    fits = b.temp(BOOL, b.locals[items.local].named_by)
    counts = [Constant(len(targets), INT), Constant(not unpacks_iterator(targets), BOOL)]
    b.emit_call(Intrinsic.COUNTED, [given, *counts], Place(fits), None, where)


def numbered(b: BodyBuilder, items: Place, k: int, where: Span) -> Place:
    index = b.temp(INT, str(k))
    b.push(Assign(Place(index), Use(Constant(k, INT)), where))
    return items.project(Index(index, where.line, checked=False))


def list_parts(b: BodyBuilder, items: Place, t: ListT, targets: list[ast.expr], where: Span) -> list[Local]:
    check_count(b, items, t, targets, where)
    parts = [b.temp(t.elem, target) for target in targets]
    if immutable(t.elem):
        for k, part in enumerate(parts):
            b.push(Assign(Place(part), Use(moved(numbered(b, items, k, where), t.elem)), where))
        return parts
    for part in reversed(parts):
        take_last(b, items, t, part, where)
    return parts


def take_last(b: BodyBuilder, items: Place, t: Type, into: Local, where: Span) -> None:
    b.emit_call(Intrinsic.POP, [b.ref_to(items, t, RefKind.MUT, None, where)], Place(into), None, where)


def guard_int(b: BodyBuilder, op: str, operands: tuple[Operand, ...], origin: ast.AST, where: Span) -> None:
    if op in ZERO_DIVISION:
        nonzero = BinaryOp("NotEq", operands[1], Constant(0, INT), where.line)
        b.assert_holds(nonzero, origin, ZERO_DIVISION[op], where, "ZeroDivisionError")
    if op in NONNEGATIVE:
        counted = BinaryOp("GtE", operands[1], Constant(0, INT), where.line)
        b.assert_holds(counted, origin, NONNEGATIVE[op], where, "ValueError")
    if op in OVERFLOWING:
        b.assert_holds(Fits(op, operands), origin, TOO_BIG, where, "OverflowError")


def check_bounds(b: BodyBuilder, items: Place, index: Index) -> None:
    where = Span(index.line, 0, index.line, 0)
    inside = Fits("Index", (Copy(Place(index.local)), length_of_place(b, items, where)))
    held = b.locals[index.local]
    held_in = projected(b.locals[items.local].ty, items, b.prog.fields())
    kind = "tuple" if isinstance(held_in, VarTupleT) else "list"
    message = f"{kind} {'assignment ' if index.store else ''}index out of range"
    b.assert_holds(inside, lambda: f"{held.text} in range", message, where, "IndexError")


def within_reach(b: BodyBuilder, place: Place) -> Place:
    for items, index in indexed(place):
        check_bounds(b, items, index)
    steps = [replace(step, checked=False) if isinstance(step, Index) else step for step in place.projection]
    return Place(place.local, tuple(steps))


def check_node_bounds(b: BodyBuilder, node: Statement | Terminator) -> None:
    reads, written = node_places(node)
    for place in [*reads, *([] if written is None else [written])]:
        for items, index in indexed(place):
            check_bounds(b, items, index)


def check_all_bounds(b: BodyBuilder) -> None:
    for number in range(len(b.blocks)):
        block = b.blocks[number]
        statements, term, b.current = block.statements, block.terminator, number
        b.landings = [b.landing_of[number]] if number in b.landing_of else []
        block.statements = []
        stored = replaced(b.locals, statements)
        for k, stmt in enumerate(statements):
            if k not in stored:
                check_node_bounds(b, statements[k + 1] if k + 1 in stored else stmt)
            b.push(stmt)
        check_node_bounds(b, term)
        b.blocks[b.current].terminator = term
    b.landings = []


def above_zero(b: BodyBuilder, count: Local, where: Span) -> Local:
    got = b.temp(BOOL, "position")
    b.push(Assign(Place(got), BinaryOp("Gt", Copy(Place(count)), Constant(0, INT), where.line), where))
    return got
