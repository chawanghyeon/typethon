import ast

from typethon.errors import error_at
from typethon.program import CheckContext
from typethon.syntax import is_none
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    KEYS,
    NONE,
    STR,
    DictT,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    components,
    immutable,
    ordered,
    show,
)

ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
BITS = (ast.BitAnd, ast.BitOr, ast.BitXor)
OPERATORS: dict[Type, tuple[type[ast.operator], ...]] = {
    INT: (*ARITHMETIC, *BITS, ast.LShift, ast.RShift),
    FLOAT: ARITHMETIC,
    BOOL: BITS,
    STR: (ast.Add,),
}


def contains(container: Type, item: Type) -> bool:
    if isinstance(container, DictT):
        return container.key == item
    if container == STR:
        return item == STR
    if item not in KEYS:
        return False
    if isinstance(container, ListT):
        return container.elem == item
    return isinstance(container, TupleT) and all(e == item for e in container.elems)


def repeated(seq: Type, node: ast.AST) -> Type:
    if isinstance(seq, ListT) and not immutable(seq.elem):
        raise error_at(node, f"`*` repeats the same {show(seq.elem)} object in CPython; build each item in a loop")
    return seq


def copied_items(seq: ListT | TupleT, node: ast.AST, operation: str = "`+`") -> Type:
    shared = [item for item in components(seq) if not immutable(item)]
    if shared:
        kind, advice = (
            ("lists", "append `copy.deepcopy` of each item in a loop")
            if isinstance(seq, ListT)
            else ("tuples", "build the tuple from `copy.deepcopy` of each item")
        )
        raise error_at(node, f"{operation} puts the same {show(shared[0])} objects in both {kind} in CPython; {advice}")
    return seq


def require_value(t: Type, node: ast.AST) -> None:
    if isinstance(t, OptT):
        raise error_at(node, f"this value is {show(t)}; check `is not None` first")


def same_type(left: Type, right: Type, node: ast.AST, message: str) -> Type:
    if {left, right} == {INT, FLOAT}:
        return FLOAT
    if left != right:
        raise error_at(node, message)
    return left


class Operators(CheckContext):
    def infer_BinOp(self, e: ast.BinOp, expected: Type | None, use: Mode) -> Type:
        left = self.expr(e.left, None, Mode.READ)
        right = self.expr(e.right, left if isinstance(left, ListT) else None, Mode.READ)
        return self.binop_type(e.op, left, right, e)

    def infer_UnaryOp(self, e: ast.UnaryOp, expected: Type | None, use: Mode) -> Type:
        if isinstance(e.op, ast.Not):
            self.condition(e.operand)
            return BOOL
        t = self.expr(e.operand, None, Mode.READ)
        if (isinstance(e.op, ast.USub | ast.UAdd) and t in (INT, FLOAT)) or (isinstance(e.op, ast.Invert) and t == INT):
            return t
        raise error_at(e, f"unsupported operand type {show(t)}")

    def infer_Compare(self, e: ast.Compare, expected: Type | None, use: Mode) -> Type:
        return self.compare(e)

    def binop_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        require_value(left, node)
        require_value(right, node)
        if (
            isinstance(op, ast.Mult)
            and INT in (left, right)
            and (STR in (left, right) or ListT in map(type, (left, right)))
        ):
            return repeated(right if left == INT else left, node)
        if isinstance(left, TupleT) and isinstance(right, TupleT) and isinstance(op, ast.Add):
            return copied_items(TupleT(left.elems + right.elems), node)
        left = same_type(left, right, node, f"unsupported operand types {show(left)} and {show(right)}")
        if isinstance(left, ListT) and isinstance(op, ast.Add):
            return copied_items(left, node)
        if left in (INT, FLOAT) and isinstance(op, ast.Div):
            return FLOAT
        if isinstance(op, OPERATORS.get(left, ())):
            return left
        raise error_at(node, f"unsupported operator for {show(left)}")

    def compare(self, e: ast.Compare) -> Type:
        if len(e.ops) != 1:
            return self.chain(e)
        op = e.ops[0]
        if isinstance(op, ast.Is | ast.IsNot):
            return self.none_test(e)
        left, right = self.operand_pair(e.left, e.comparators[0])
        if isinstance(op, ast.In | ast.NotIn):
            if not contains(right, left):
                raise error_at(
                    e,
                    "`in` takes a dict key, a substring, or an int, str or bool in a list or tuple; "
                    f"got {show(left)} in {show(right)}",
                )
            return BOOL
        return self.order(op, left, right, e)

    def operand_pair(self, left: ast.expr, right: ast.expr) -> tuple[Type, Type]:
        if isinstance(left, ast.List) and not left.elts:
            right_type = self.expr(right, None, Mode.READ)
            return self.expr(left, right_type, Mode.READ), right_type
        left_type = self.expr(left, None, Mode.READ)
        return left_type, self.expr(right, left_type, Mode.READ)

    def chain(self, e: ast.Compare) -> Type:
        if any(isinstance(op, ast.In | ast.NotIn | ast.Is | ast.IsNot) for op in e.ops):
            raise error_at(e, "`in` and `is` cannot be chained; split the test with `and`")
        types = [self.expr(x, None, Mode.READ) for x in [e.left, *e.comparators]]
        for op, left, right in zip(e.ops, types, types[1:], strict=False):
            self.order(op, left, right, e)
        return BOOL

    def order(self, op: ast.cmpop, left: Type, right: Type, e: ast.Compare) -> Type:
        left = same_type(left, right, e, f"cannot compare {show(left)} with {show(right)}")
        if ordered(left) or (isinstance(op, ast.Eq | ast.NotEq) and left != NONE):
            return BOOL
        raise error_at(e, f"unsupported comparison for {show(left)}")

    def none_test(self, e: ast.Compare) -> Type:
        right = e.comparators[0]
        if not is_none(right):
            raise error_at(e, "`is` only compares with None, like `x is None`")
        t = self.expr(e.left, None, Mode.READ)
        if not isinstance(t, OptT):
            raise error_at(e, f"this value is {show(t)} and never None")
        return BOOL
