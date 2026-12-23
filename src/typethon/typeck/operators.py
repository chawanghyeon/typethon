import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.datetimes import binary, unary
from typethon.middle.program import SET_OPERATORS, Intrinsic, Rewrite
from typethon.middle.special import BINARY, REFLECTED, UNARY
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    NONE,
    NUMBERS,
    STR,
    TEXTS,
    DictT,
    EnumT,
    ListT,
    Mode,
    OpaqueRules,
    OpaqueT,
    OptT,
    ParamT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    copied_items,
    hashable,
    member_help,
    opaque_rules,
    ordered,
    plain,
    shared_items,
    show,
    temporal,
    wrapped_by,
)
from typethon.syntax.astutil import empty_set, is_none, placed, source_text, stands_for, write_as
from typethon.typeck.collect import signed_literal
from typethon.typeck.context import CheckContext

ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
BITS = (ast.BitAnd, ast.BitOr, ast.BitXor)
OPERATORS: dict[Type, tuple[type[ast.operator], ...]] = {
    INT: (*ARITHMETIC, *BITS, ast.LShift, ast.RShift, ast.Pow),
    FLOAT: (*ARITHMETIC, ast.Pow),
    BOOL: BITS,
    STR: (ast.Add,),
    BYTES: (ast.Add,),
}


OPERATOR_SYMBOLS: dict[type[ast.cmpop], str] = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.Gt: ">",
    ast.LtE: "<=",
    ast.GtE: ">=",
}
COMPARING: dict[type[ast.cmpop], str] = {
    ast.Eq: "__eq__",
    ast.NotEq: "__eq__",
    ast.Lt: "__lt__",
    ast.Gt: "__gt__",
    ast.LtE: "__le__",
    ast.GtE: "__ge__",
}
MIRRORED: dict[type[ast.cmpop], str] = {ast.Gt: "__lt__", ast.GtE: "__le__", ast.Lt: "__gt__", ast.LtE: "__ge__"}
COMBINED = frozenset((INT, FLOAT))
COMPARED = frozenset((INT, FLOAT, BOOL))


def joined(left: Type, right: Type, numbers: frozenset[Type]) -> Type | None:
    if left == right:
        return left
    if isinstance(left, SetT) and isinstance(right, SetT) and left.elem == right.elem:
        return left
    if {left, right} <= numbers:
        return FLOAT if FLOAT in (left, right) else INT
    return None


def found_by_equality(elem: Type, item: Type) -> bool:
    return (elem == item and hashable(item)) or {elem, item} == COMBINED


def contains(container: Type, item: Type) -> bool:
    if isinstance(container, DictT):
        return container.key == item
    if isinstance(container, SetT):
        return container.elem == item
    if container in TEXTS:
        return item == container or (container == BYTES and item == INT)
    if isinstance(container, ListT):
        return found_by_equality(container.elem, item)
    return isinstance(container, TupleT) and all(found_by_equality(e, item) for e in container.elems)


def sought(container: Type) -> Type | None:
    if isinstance(container, DictT):
        return container.key
    return container.elem if isinstance(container, ListT | SetT) else None


def repeated(seq: Type, node: ast.AST) -> Type:
    if isinstance(seq, ListT) and shared_items(seq):
        raise error_at(
            node,
            Code.SHARED_REFERENCE,
            f"`*` repeats the same {show(seq.elem)} object in CPython",
            help_only("build each item in a loop"),
        )
    return seq


def require_value(t: Type, node: ast.AST) -> None:
    if isinstance(t, OptT):
        raise error_at(node, Code.OPTIONAL_VALUE, f"this value is {show(t)}", help_only("check `is not None` first"))
    if isinstance(t, UnionT):
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, f"this value may be any of {show(t)}", member_help(t))


def same_type(left: Type, right: Type, numbers: frozenset[Type], node: ast.AST, message: str) -> Type:
    t = joined(left, right, numbers)
    if t is None:
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message)
    return t


def operation(node: ast.AST, symbol: str) -> str:
    written = stands_for(node)
    return f"`{symbol}`" if isinstance(written, ast.BinOp | ast.AugAssign) else f"`{source_text(node)}`"


def exponent(node: ast.AST) -> ast.expr | None:
    return node.right if isinstance(node, ast.BinOp) else node.value if isinstance(node, ast.AugAssign) else None


def negative_literal(e: ast.expr | None) -> bool:
    whole = None if e is None else signed_literal(e)
    return whole is not None and whole < 0


def gives_float(op: ast.operator, node: ast.AST) -> bool:
    return isinstance(op, ast.Div) or (isinstance(op, ast.Pow) and negative_literal(exponent(node)))


def combined_opaque(rules: OpaqueRules, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
    step = rules.binary(op, left, right)
    if step is None:
        message = f"unsupported operand types {show(left)} and {show(right)}"
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message, help_only(rules.advice))
    return step[0]


class Operators(CheckContext):
    def infer_BinOp(self, e: ast.BinOp, expected: Type | None, use: Mode) -> Type:
        left = self.expr(e.left, None, Mode.READ)
        joined = self.distinct_operator(e, left)
        if joined is not None:
            return joined
        method = BINARY.get(type(e.op))
        called = self.by_method(e, method, e.left, [e.right], left)
        if called is not None:
            return called
        right = self.expr(e.right, left if isinstance(left, ListT | SetT | DictT) else None, Mode.READ)
        left, right = self.held_value(e.left, left), self.held_value(e.right, right)
        if self.reflected_method(e, left, right):
            return self.reflected_binop(e, right)
        return plain(self.binop_type(e.op, left, right, e))

    def reflected_method(self, e: ast.BinOp, left: Type, right: Type) -> bool:
        method = REFLECTED.get(type(e.op))
        return method is not None and left != right and self.method_of(right, method) is not None

    def reflected_binop(self, e: ast.BinOp, right: Type) -> Type:
        call, _ = self.operator_call(e, REFLECTED[type(e.op)], e.right, [e.left], right)
        self.reflected.add(call)
        return self.rewrite_as(e, Rewrite(call))

    def held_value(self, e: ast.expr, t: Type, wanted: Type | None = None) -> Type:
        if not isinstance(t, EnumT) or not self.enums[t.name].mixin:
            return t
        value = self.enums[t.name].value_type()
        if wanted not in (None, value):
            return t
        self.value_reads[e] = value
        return value

    def rewrite_as(self, e: ast.expr, rewrite: Rewrite) -> Type:
        self.rewrites[e] = rewrite
        return self.types[rewrite.call]

    def by_method(self, e: ast.expr, method: str | None, base: ast.expr, given: list[ast.expr], t: Type) -> Type | None:
        if method is None or self.method_of(t, method) is None:
            return None
        return self.rewrite_as(e, Rewrite(self.operator_call(e, method, base, given, t)[0]))

    def infer_UnaryOp(self, e: ast.UnaryOp, expected: Type | None, use: Mode) -> Type:
        if isinstance(e.op, ast.Not):
            self.condition(e.operand)
            return BOOL
        t = self.expr(e.operand, None, Mode.READ)
        method = UNARY.get(type(e.op))
        called = self.by_method(e, method, e.operand, [], t)
        if called is not None:
            return called
        require_value(t, e)
        if temporal(t) and unary(e.op, t) is not None:
            return t
        step = t.rules.unary(e.op) if isinstance(t, OpaqueT) else None
        if step is not None:
            return step[0]
        if (isinstance(e.op, ast.USub | ast.UAdd) and t in NUMBERS) or (isinstance(e.op, ast.Invert) and t == INT):
            return plain(t)
        raise error_at(e, Code.UNSUPPORTED_OPERATOR, f"unsupported operand type {show(t)}")

    def infer_Compare(self, e: ast.Compare, expected: Type | None, use: Mode) -> Type:
        return self.compare(e)

    def binop_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        if temporal(left) or temporal(right):
            return self.temporal_operands(op, left, right, node)
        return self.value_binop_type(op, left, right, node)

    def value_binop_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        require_value(left, node)
        require_value(right, node)
        rules = opaque_rules(left, right)
        if rules is not None and rules.advice:
            return combined_opaque(rules, op, left, right, node)
        return self.combined_type(op, left, right, node)

    def combined_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        if (
            isinstance(op, ast.Mult)
            and INT in (left, right)
            and any(t in TEXTS or isinstance(t, ListT) for t in (left, right))
        ):
            return repeated(right if left == INT else left, node)
        if isinstance(left, TupleT) and isinstance(right, TupleT) and isinstance(op, ast.Add):
            return copied_items(TupleT(left.elems + right.elems), node)
        left = same_type(left, right, COMBINED, node, f"unsupported operand types {show(left)} and {show(right)}")
        if isinstance(left, ListT) and isinstance(op, ast.Add):
            return left if node in self.only_read else copied_items(left, node, operation(node, "+"))
        if isinstance(left, SetT | DictT) and type(op) in (SET_OPERATORS if isinstance(left, SetT) else (ast.BitOr,)):
            return left if isinstance(left, SetT) else self.merged(left, node)
        if left in NUMBERS and gives_float(op, node):
            return FLOAT
        if isinstance(op, OPERATORS.get(left, ())):
            return left
        stands = help_only(f"`{show(left)}` stands for every type; take a concrete type such as `int` in its place")
        raise error_at(
            node,
            Code.UNSUPPORTED_OPERATOR,
            f"unsupported operator for {show(left)}",
            stands if isinstance(left, ParamT) else None,
        )

    def temporal_operands(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        found = binary(op, left, right)
        if found is None:
            raise error_at(node, Code.UNSUPPORTED_OPERATOR, f"unsupported operand types {show(left)} and {show(right)}")
        return found[1]

    def merged(self, t: DictT, node: ast.AST) -> Type:
        operands: list[ast.expr] = []
        if isinstance(node, ast.BinOp):
            operands = [node.left, node.right]
        elif isinstance(node, ast.AugAssign):
            operands = [node.value]
        for operand in operands if shared_items(t) else []:
            if self.is_variable_place(operand):
                copied_items(t, node, operation(node, "|"))
            self.uses[operand] = Mode.OWN
        return t

    def compare(self, e: ast.Compare) -> Type:
        if len(e.ops) != 1:
            return self.chain(e)
        op = e.ops[0]
        if isinstance(op, ast.Is | ast.IsNot):
            return self.none_test(e)
        left, right = self.operand_pair(e.left, e.comparators[0], isinstance(op, ast.In | ast.NotIn))
        if isinstance(op, ast.In | ast.NotIn):
            if self.method_of(right, "__contains__") is not None:
                return self.contained(e, isinstance(op, ast.NotIn), right)
            if isinstance(right, ListT) and right.elem == left and self.method_of(left, "__eq__") is not None:
                return self.searched(e, isinstance(op, ast.NotIn))
            item = sought(right)
            if wrapped_by(left, item):
                left = self.coerce(e.left, left, item, Mode.READ)
            elif item is not None:
                left = self.held_value(e.left, left, item)
            if not contains(right, left):
                raise error_at(
                    e,
                    Code.UNSUPPORTED_OPERATOR,
                    "`in` takes a dict key, a substring, an int, str or bool in a list or tuple, "
                    "or an int among floats or a float among ints; "
                    f"got {show(left)} in {show(right)}",
                )
            return BOOL
        return self.order(op, left, right, e)

    def contained(self, e: ast.Compare, negate: bool, container: Type) -> Type:
        call, _ = self.operator_call(e, "__contains__", e.comparators[0], [e.left], container)
        return self.found_by(e, call, negate)

    def found_by(self, e: ast.Compare, call: ast.Call, negate: bool) -> Type:
        self.reflected.add(call)
        self.rewrites[e] = Rewrite(call, negate=negate)
        return BOOL

    def searched(self, e: ast.Compare, negate: bool) -> Type:
        f = placed(ast.Attribute(e.comparators[0], "__contains__", ast.Load()), e)
        call = placed(ast.Call(f, [e.left], []), e)
        write_as(call, e)
        self.calls[call], self.arguments[call] = Intrinsic.LIST_HAS, [e.left]
        self.types[call], self.uses[call] = BOOL, Mode.OWN
        self.receivers.add(call)
        return self.found_by(e, call, negate)

    def operand_pair(self, left: ast.expr, right: ast.expr, searched: bool = False) -> tuple[Type, Type]:
        if (isinstance(left, ast.List) and not left.elts) or empty_set(left):
            right_type = self.expr(right, None, Mode.READ)
            return self.expr(left, right_type, Mode.READ), right_type
        if isinstance(left, ast.Tuple):
            right_type = self.expr(right, None, Mode.READ)
            hint = sought(right_type) if searched else right_type
            return self.expr(left, hint if isinstance(hint, VarTupleT) else None, Mode.READ), right_type
        left_type = self.expr(left, None, Mode.READ)
        self.hinted.add(right)
        right_type = self.expr(right, plain(left_type), Mode.READ)
        if right_type == JSONV and self.any_held(left) is not None:
            left_type = self.expr(left, right_type, Mode.READ)
        if wrapped_by(left_type, right_type):
            left_type = self.coerce(left, left_type, right_type, Mode.READ)
        return self.held_value(left, left_type, right_type), self.held_value(right, right_type, left_type)

    def chain(self, e: ast.Compare) -> Type:
        if any(isinstance(op, ast.In | ast.NotIn | ast.Is | ast.IsNot) for op in e.ops):
            raise error_at(
                e, Code.UNSUPPORTED_OPERATOR, "`in` and `is` cannot be chained", help_only("split the test with `and`")
            )
        types = [self.expr(x, None, Mode.READ) for x in [e.left, *e.comparators]]
        for op, left, right in zip(e.ops, types, types[1:], strict=False):
            self.order(op, left, right, e)
        return BOOL

    def order_method(self, op: ast.cmpop, t: Type) -> tuple[str | None, bool]:
        choices = ((COMPARING.get(type(op)), False), (MIRRORED.get(type(op)), True))
        return next((c for c in choices if c[0] is not None and self.method_of(t, c[0])), (None, False))

    def user_order(self, op: ast.cmpop, t: Type, e: ast.Compare) -> Type | None:
        name, swapped = self.order_method(op, t)
        if name is None:
            if type(op) in MIRRORED and any(self.method_of(t, m) is not None for m in MIRRORED.values()):
                raise error_at(
                    e,
                    Code.UNSUPPORTED_OPERATOR,
                    f"`{show(t)}` has no method for `{OPERATOR_SYMBOLS[type(op)]}`; CPython raises TypeError here",
                    help_only("define the method, or compare with an operator the class defines"),
                )
            return None
        if len(e.ops) != 1:
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"a chained comparison of `{show(t)}` objects calls `{name}`, which would run twice",
            )
        if name == "__eq__":
            self.one_equality(t, e)
        first, second = (e.comparators[0], e.left) if swapped else (e.left, e.comparators[0])
        call, _ = self.operator_call(e, name, first, [second], t)
        if swapped:
            self.reflected.add(call)
        self.rewrites[e] = Rewrite(call, negate=isinstance(op, ast.NotEq))
        return BOOL

    def order(self, op: ast.cmpop, left: Type, right: Type, e: ast.Compare) -> Type:
        rules = opaque_rules(left, right)
        if left != right and rules is not None and rules.meets:
            if not {left, right} & {*rules.meets}:
                raise error_at(e, Code.UNSUPPORTED_OPERATOR, f"cannot compare {show(left)} with {show(right)}")
            return BOOL
        self.distinct_comparison(left, right, e)
        left = same_type(left, right, COMPARED, e, f"cannot compare {show(left)} with {show(right)}")
        self.reject_exception_compare(e, left)
        user = self.user_order(op, left, e)
        if user is not None:
            return user
        plain = self.plain_class(left, e, "eq")
        if plain is not None:
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"`{plain}` objects compare by identity in CPython",
                help_only(
                    "remove `eq=False` to compare fields"
                    if self.classes[plain].dataclass
                    else "add `@dataclass` to compare fields"
                ),
            )
        if ordered(left) or isinstance(left, SetT) or (isinstance(op, ast.Eq | ast.NotEq) and left != NONE):
            return BOOL
        if isinstance(left, EnumT) and self.enums[left.name].mixin:
            for side in (e.left, e.comparators[0]):
                self.held_value(side, left)
            return BOOL
        if isinstance(left, EnumT):
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"the members of `{left.name}` have no order, as in CPython",
                help_only("compare their `.value`s"),
            )
        raise error_at(e, Code.UNSUPPORTED_OPERATOR, f"unsupported comparison for {show(left)}")

    def none_test(self, e: ast.Compare) -> Type:
        right = e.comparators[0]
        typed = self.type_test(e)
        if typed is not None:
            return typed
        if not is_none(right):
            left, other = self.operand_pair(e.left, right)
            if isinstance(left, EnumT) and left == other:
                return BOOL
            raise error_at(
                e, Code.UNSUPPORTED_OPERATOR, "`is` compares with None, like `x is None`, or two members of one enum"
            )
        t = self.unnarrowed(e.left)
        if t == JSONV:
            call, _ = self.operator_call(e, "is_null", e.left, [], t)
            self.rewrites[e] = Rewrite(call, negate=isinstance(e.ops[0], ast.IsNot))
            return BOOL
        if not isinstance(t, OptT):
            answer = isinstance(e.ops[0], ast.IsNot)
            raise error_at(
                e,
                Code.OPTIONAL_VALUE,
                f"this value is {show(t)} and never None",
                help_only(f"leave out `{source_text(e)}`, which is always {answer}"),
            )
        return BOOL
