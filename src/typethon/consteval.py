import ast
import operator
from collections.abc import Callable

from typethon.errors import error_at

MAX_ITEMS = 2**20
BINARY: dict[type[ast.operator], Callable[..., object]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
}
UNARY: dict[type[ast.unaryop], Callable[..., object]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Invert: operator.invert,
}


def checked(value: object, node: ast.AST) -> object:
    if isinstance(value, int) and not isinstance(value, bool) and not -(2**63) <= value < 2**63:
        raise error_at(node, "integer result does not fit in 64 bits")
    if isinstance(value, str | tuple) and len(value) > MAX_ITEMS:
        raise too_long(len(value), node)
    return value


def too_long(size: int, node: ast.AST) -> Exception:
    return error_at(
        node, f"this constant would hold {size} characters or items; the limit is {MAX_ITEMS}, so build it at run time"
    )


def repeated_size(left: object, right: object) -> int:
    seq, count = (left, right) if isinstance(left, str | tuple) else (right, left)
    if isinstance(seq, str | tuple) and isinstance(count, int):
        return len(seq) * max(count, 0)
    return 0


class Evaluator:
    def value(self, e: ast.expr) -> object:
        return getattr(self, f"value_{type(e).__name__}")(e)

    def value_Constant(self, e: ast.Constant) -> object:
        return e.value

    def value_Tuple(self, e: ast.Tuple) -> object:
        return tuple(self.value(x) for x in e.elts)

    def value_UnaryOp(self, e: ast.UnaryOp) -> object:
        return checked(UNARY[type(e.op)](self.value(e.operand)), e)

    def value_BinOp(self, e: ast.BinOp) -> object:
        left, right = self.value(e.left), self.value(e.right)
        if isinstance(e.op, ast.Mult) and repeated_size(left, right) > MAX_ITEMS:
            raise too_long(repeated_size(left, right), e)
        try:
            result = BINARY[type(e.op)](left, right)
        except (ZeroDivisionError, ValueError) as err:
            raise error_at(e, f"evaluating this constant raises {type(err).__name__} in CPython: {err}") from None
        return checked(result, e)


def literal(value: object, node: ast.expr) -> ast.expr:
    if isinstance(value, tuple):
        elts = [literal(v, node) for v in value]
        return ast.copy_location(ast.Tuple(elts=elts, ctx=ast.Load()), node)
    assert value is None or isinstance(value, int | float | str)
    return ast.copy_location(ast.Constant(value), node)


def fold(e: ast.expr) -> ast.expr:
    return literal(Evaluator().value(e), e)
