import ast
from collections.abc import Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.types import leaves_64_bits
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import DISPLAYS, display_items
from typethon.validate.constant_shape import CONSTANT_OPERATORS

MAX_ITEMS = 2**20
MAX_BITS = 4096


def wide(node: ast.AST) -> Exception:
    return error_at(node, Code.INTEGER_OVERFLOW, "integer result does not fit in 64 bits")


def held(value: object, node: ast.AST) -> object:
    if leaves_64_bits(value):
        raise wide(node)
    return value


def checked(value: object, node: ast.AST) -> object:
    if isinstance(value, complex):
        raise error_at(node, Code.INVALID_CONSTANT, "this constant is a complex number, which typethon does not have")
    if isinstance(value, str | bytes | tuple) and len(value) > MAX_ITEMS:
        raise too_long(len(value), node)
    return value


def too_long(size: int, node: ast.AST) -> Exception:
    return error_at(
        node,
        Code.LIMIT_EXCEEDED,
        f"this constant would hold {size} characters or items; the limit is {MAX_ITEMS}, so build it at run time",
    )


def repeated_size(left: object, right: object) -> int:
    seq, count = (left, right) if isinstance(left, str | bytes | tuple) else (right, left)
    if isinstance(seq, str | bytes | tuple) and isinstance(count, int):
        return len(seq) * max(count, 0)
    return 0


def bits_needed(op: ast.operator, left: object, right: object) -> int:
    if not isinstance(left, int) or not isinstance(right, int) or abs(left) < (2 if isinstance(op, ast.Pow) else 1):
        return 0
    if isinstance(op, ast.Pow):
        return left.bit_length() * right
    return left.bit_length() + right if isinstance(op, ast.LShift) else 0


class Evaluator:
    def __init__(self, members: Mapping[ast.expr, object]) -> None:
        self.members = members

    def value(self, e: ast.expr) -> object:
        return getattr(self, f"value_{type(e).__name__}")(e)

    def operand(self, e: ast.expr) -> object:
        value = self.value(e)
        if isinstance(value, ast.expr):
            raise error_at(
                e,
                Code.INVALID_CONSTANT,
                f"`{source_text(e)}` is an enum member, and a constant computes only with literals",
                help_only("write the result as a literal, or compute it inside a function"),
            )
        return value

    def value_Constant(self, e: ast.Constant) -> object:
        return e.value

    def value_Attribute(self, e: ast.Attribute) -> object:
        return self.members.get(e, e)

    def value_Tuple(self, e: ast.Tuple) -> object:
        return tuple(held(self.value(x), x) for x in e.elts)

    def value_UnaryOp(self, e: ast.UnaryOp) -> object:
        return checked(CONSTANT_OPERATORS[type(e.op)](self.operand(e.operand)), e)

    def value_BinOp(self, e: ast.BinOp) -> object:
        left, right = self.operand(e.left), self.operand(e.right)
        if isinstance(e.op, ast.Mult) and repeated_size(left, right) > MAX_ITEMS:
            raise too_long(repeated_size(left, right), e)
        if bits_needed(e.op, left, right) > MAX_BITS:
            raise wide(e)
        try:
            result = CONSTANT_OPERATORS[type(e.op)](left, right)
        except (ArithmeticError, ValueError) as err:
            raise error_at(
                e, Code.INVALID_CONSTANT, f"evaluating this constant raises {type(err).__name__} in CPython: {err}"
            ) from None
        return checked(result, e)


def literal(value: object, node: ast.expr) -> ast.expr:
    if isinstance(value, tuple):
        elts = [literal(v, node) for v in value]
        return placed(ast.Tuple(elts=elts, ctx=ast.Load()), node)
    if isinstance(value, ast.expr):
        return value
    assert value is None or isinstance(value, int | float | str | bytes)
    return placed(ast.Constant(value), node)


def folded_display(display: ast.expr, members: Mapping[ast.expr, object]) -> ast.expr:
    elts = [fold(x, members) for x in display_items(display)]
    if not isinstance(display, DISPLAYS):
        return fold(display, members)
    kind = type(display)
    return placed(kind(elts=elts) if kind is ast.Set else kind(elts=elts, ctx=ast.Load()), display)


def fold(e: ast.expr, members: Mapping[ast.expr, object] | None = None) -> ast.expr:
    known = members or {}
    if isinstance(e, ast.Call):
        return placed(ast.Call(e.func, [folded_display(a, known) for a in e.args], []), e)
    return literal(held(Evaluator(known).value(e), e), e)
