import ast
import sys

from typethon.diagnostics.errors import Span
from typethon.middle.types import INT
from typethon.mir.body import (
    Assign,
    BinaryOp,
    Constant,
    Copy,
    Fits,
    Index,
    Len,
    Operand,
    Place,
    Statement,
    Terminator,
    indexed,
    node_places,
)
from typethon.mir.build_state import BodyBuilder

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
    length = b.temp(INT, f"len({b.locals[items.local].text})")
    b.push(Assign(Place(length), Len(items), where))
    return Copy(Place(length))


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
    message = "list assignment index out of range" if index.store else "list index out of range"
    b.assert_holds(inside, f"{b.locals[index.local].text} in range", message, where, "IndexError")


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
        for stmt in statements:
            check_node_bounds(b, stmt)
            b.push(stmt)
        check_node_bounds(b, term)
        b.blocks[b.current].terminator = term
    b.landings = []
