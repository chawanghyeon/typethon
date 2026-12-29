import ast
from collections.abc import Sequence
from dataclasses import replace
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.lowering.builtin_lowering import IN_RANGE, KEYS
from typethon.middle.key_calls import key_sides
from typethon.middle.program import SET_OPERATORS, Intrinsic, Rewrite, Taken, Taking
from typethon.middle.shared_copies import copied_items
from typethon.middle.special import BINARY, REFLECTED, UNARY, ancestry, shown_by_class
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
    combined_by,
    fits,
    hashable,
    immutable,
    opaque_rules,
    ordered,
    parted,
    parts_of,
    plain,
    present,
    refinements,
    required_type,
    shared_items,
    show,
    wrapped_by,
)
from typethon.syntax.astutil import placed, source_text, stands_for, write_as
from typethon.syntax.calls import calls_builtin, empty_set, method_call, starred
from typethon.syntax.expressions import bool_literal, compares_identity, impure, is_none, named, string_literal
from typethon.syntax.new_nodes import called, constants_at, loaded, store_name
from typethon.syntax.walk import walk
from typethon.typeck.annotations import narrowed_fix, signed_literal
from typethon.typeck.any_lending import holds_any, read_as_lent
from typethon.typeck.any_paths import null_as_any
from typethon.typeck.arguments import read_again, rewritten_call
from typethon.typeck.conditions import each_leaf, narrowing, unnarrowed
from typethon.typeck.distinct import distinct_comparison, distinct_of, distinct_operator, read_as_base, read_beside
from typethon.typeck.enum_calls import held_value
from typethon.typeck.exception_values import reject_exception_compare
from typethon.typeck.given_nones import one_answer
from typethon.typeck.instance_tests import type_test
from typethon.typeck.item_evidence import item_type_shown
from typethon.typeck.iteration import comprehension_over, dict_view, kept_view, listed_argument
from typethon.typeck.lineage import method_named
from typethon.typeck.method_calls import base_type, operator_call, rewrite_as, taking
from typethon.typeck.narrowing import NUMBER, any_held, narrow, path_key, tested_key
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_steps import open_compare, open_operator, refuse_chained
from typethon.typeck.open_types import asked_early
from typethon.typeck.places import is_variable_place, lends, reads_of, require_value, variable_place
from typethon.typeck.returns import lent_value
from typethon.typeck.shown import has_equality, one_equality, plain_class
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import percent_call
from typethon.typeck.typed_dict_calls import asks_key
from typethon.typeck.typed_reads import changed_first, ordered_first, typed_first, typed_or_converted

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
NONE_TESTS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.Is,
    ast.NotEq: ast.IsNot,
    ast.Is: ast.Is,
    ast.IsNot: ast.IsNot,
}
Side = tuple[ast.expr, Type]
COMBINED = frozenset((INT, FLOAT))
COMPARED = frozenset((INT, FLOAT, BOOL))
MADE_HERE = (ast.List, ast.Set, ast.Dict, ast.Tuple, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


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
    return parted(container) and all(found_by_equality(e, item) for e in parts_of(container))


JSON_KEYS: dict[Type, str] = {STR: "$key_text", INT: "$key_int"}


def sought(container: Type) -> Type | None:
    if isinstance(container, DictT):
        return container.key
    return container.elem if isinstance(container, ListT | SetT) else None


def same_each_time(cx: FnCtxt, node: ast.AST) -> bool:
    shown = display_of(node.left, node.right) if isinstance(node, ast.BinOp) else None
    return shown is not None and all(is_none(e) or (e in cx.types and immutable(cx.types[e])) for e in shown.elts)


def display_of(left: ast.expr, right: ast.expr) -> ast.List | None:
    return left if isinstance(left, ast.List) else right if isinstance(right, ast.List) else None


def repeated(cx: FnCtxt, seq: Type, node: ast.AST) -> Type:
    if isinstance(seq, ListT) and shared_items(seq) and not same_each_time(cx, node):
        raise error_at(
            node,
            Code.SHARED_REFERENCE,
            f"`*` repeats the same {show(seq.elem)} object in CPython",
            help_only("build each item in a loop"),
        )
    return seq


def same_type(left: Type, right: Type, numbers: frozenset[Type], node: ast.AST, message: str) -> Type:
    t = joined(left, right, numbers)
    if t is None:
        fix = counted_fix(node, left, right) or number_as_text(node, left, right)
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message, fix)
    return t


def number_as_text(node: ast.AST, left: Type, right: Type) -> Fix | None:
    if STR not in (left, right) or not {left, right} <= {STR, INT, FLOAT}:
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        number = node.right if left == STR else node.left
    elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and left == STR:
        number = node.value
    else:
        return None
    return help_only(f"`+` joins two texts; write the number as one: `str({source_text(number)})`")


def compared_type(cx: FnCtxt, left: Type, right: Type, e: ast.Compare) -> Type:
    t = joined(left, right, COMPARED)
    if t is None:
        message = f"cannot compare {show(left)} with {show(right)}"
        raise error_at(e, Code.UNSUPPORTED_OPERATOR, message, member_value(cx, left, right, e))
    return t


def member_value(cx: FnCtxt, left: Type, right: Type, e: ast.Compare) -> Fix | None:
    for side, t, other in ((e.left, left, right), (e.comparators[0], right, left)):
        enum = cx.enums.get(t.name) if isinstance(t, EnumT) and len(e.ops) == 1 else None
        if enum is not None and not enum.data and enum.value_type() == other:
            fix = narrowed_fix(side, "{}.value")
            return replace(fix, message=f"compare the value of the member: `{fix.edits[0].content}`")
    return None


def counted_fix(node: ast.AST, left: Type, right: Type) -> Fix | None:
    if BOOL not in (left, right) or not {left, right} <= {BOOL, INT, FLOAT}:
        return None
    if isinstance(node, ast.BinOp):
        counted = [e for e, t in ((node.left, left), (node.right, right)) if t == BOOL]
    elif isinstance(node, ast.AugAssign) and left != BOOL:
        counted = [node.value]
    else:
        return None
    texts = [f"int({source_text(e)})" for e in counted]
    said = " and ".join(f"`{text}`" for text in texts)
    return Fix(f"count a bool as a number: {said}", Applicability.SAFE, tuple(map(replaced, counted, texts)))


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
    step = combined_by(rules, op, left, right)
    if step is None:
        message = f"unsupported operand types {show(left)} and {show(right)}"
        advice = help_only(rules.advice) if rules.advice else None
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message, advice)
    return step[0]


def unadvised(left: Type, right: Type) -> OpaqueRules | None:
    held = [t.rules for t in (left, right) if isinstance(t, OpaqueT)]
    return next((rules for rules in held if rules.binary is not None and not rules.advice), None)


def display_hint(e: ast.expr, expected: Type | None) -> Type | None:
    if isinstance(e, ast.List) and isinstance(expected, VarTupleT):
        return None
    shown = isinstance(e, ast.BinOp | ast.Dict | ast.List | ast.Set | ast.Tuple) or empty_set(e)
    return expected if shown and isinstance(expected, ListT | SetT | DictT) else None


def refuse_views(cx: FnCtxt, e: ast.BinOp) -> None:
    if type(e.op) in SET_OPERATORS and dict_view(cx, e.left) is None:
        view = dict_view(cx, e.right)
        if view is not None and view[1].attr == "keys":
            if isinstance(cx.enter.expr(cx, e.left, None, Mode.READ), SetT):
                e.right = called(KEYS, [view[1].value], e.right)
                return
    views = [view for view in (dict_view(cx, e.left), dict_view(cx, e.right)) if view is not None]
    sets = len(views) == 2 and all(f.attr != "values" for _, f in views) and type(e.op) in SET_OPERATORS
    if views:
        raise kept_view([call for call, _ in views], "set" if sets else "")


def holds_any_items(t: Type) -> bool:
    return type(t) is ListT and (holds_any(t) or holds_any(t.elem))


def widens(cx: FnCtxt, left: Type, right: ast.expr) -> bool:
    held = refinements(left)
    fixed = any(distinct_of(cx, t) is not None for t in held) or any(isinstance(n, MADE_HERE) for n in walk(right))
    return bool(held) and not fixed


def right_operand(cx: FnCtxt, e: ast.BinOp, left: Type, expected: Type | None) -> Type:
    hint = left if isinstance(left, ListT | SetT | DictT) else display_hint(e.right, expected)
    if isinstance(e.op, ast.BitAnd | ast.Sub):
        read_beside(cx, left, e.right)
    elif hint is left and widens(cx, left, e.right):
        right = cx.enter.expr(cx, e.right, None, Mode.READ)
        hint = left if right != left or fits(right, left) else None
    return cx.enter.expr(cx, e.right, hint, Mode.READ)


def infer_BinOp(cx: FnCtxt, e: ast.BinOp, expected: Type | None, use: Mode) -> Type:
    refuse_views(cx, e)
    left = cx.enter.expr(cx, e.left, display_hint(e.left, expected), Mode.READ)
    joined = distinct_operator(cx, e, left) or open_operator(cx, e, e.op, [e.left, e.right], [left])
    if joined is None and isinstance(e.op, ast.Mod):
        joined = percent_call(cx, e, held_value(cx, e.left, left))
    if joined is not None:
        return joined
    method = BINARY.get(type(e.op))
    called = by_method(cx, e, method, [e.left, e.right], left)
    if called is not None:
        return called
    right = right_operand(cx, e, left, expected)
    if isinstance(e.op, ast.Add) and isinstance(e.left, ast.List) and left != right and holds_any_items(right):
        left = cx.enter.expr(cx, e.left, right, Mode.READ)
    left, right = held_value(cx, e.left, left), held_value(cx, e.right, right)
    if reflected_method(cx, e, left, right):
        return reflected_binop(cx, e, right)
    return open_operator(cx, e, e.op, [e.left, e.right], [right]) or operated_type(cx, e, left, right)


def operated_type(cx: FnCtxt, e: ast.BinOp, left: Type, right: Type) -> Type:
    t = plain(binop_type(cx, e.op, left, right, e))
    of_view = isinstance(t, SetT) and key_sides(e, cx.calls) != [e.left, e.right]
    return SetT(t.elem) if of_view else t


def reflected_method(cx: FnCtxt, e: ast.BinOp | ast.AugAssign, left: Type, right: Type) -> bool:
    method = REFLECTED.get(type(e.op))
    return method is not None and left != right and method_named(cx, right, method) is not None


def reflected_binop(cx: FnCtxt, e: ast.BinOp, right: Type) -> Type:
    call, _ = operator_call(cx, e, REFLECTED[type(e.op)], [e.right, e.left], right)
    cx.reflected.add(call)
    return rewrite_as(cx, e, Rewrite(call))


def by_method(cx: FnCtxt, e: ast.expr, method: str | None, operands: list[ast.expr], t: Type) -> Type | None:
    if method is None or method_named(cx, t, method) is None:
        return None
    return rewrite_as(cx, e, Rewrite(operator_call(cx, e, method, operands, t)[0]))


def infer_UnaryOp(cx: FnCtxt, e: ast.UnaryOp, expected: Type | None, use: Mode) -> Type:
    if isinstance(e.op, ast.Not):
        cx.enter.condition(cx, e.operand)
        return BOOL
    t = cx.enter.expr(cx, e.operand, None, Mode.READ)
    method = UNARY.get(type(e.op))
    called = open_operator(cx, e, e.op, [e.operand], [t]) or by_method(cx, e, method, [e.operand], t)
    if called is not None:
        return called
    require_value(cx, t, e, e.operand)
    t = held_value(cx, e.operand, t, INT)
    step = t.rules.unary(e.op) if isinstance(t, OpaqueT) else None
    if step is not None:
        return step[0]
    if (isinstance(e.op, ast.USub | ast.UAdd) and t in NUMBERS) or (isinstance(e.op, ast.Invert) and t == INT):
        return plain(t)
    raise error_at(e, Code.UNSUPPORTED_OPERATOR, f"unsupported operand type {show(t)}", held_help(cx, e.operand, t))


def infer_Compare(cx: FnCtxt, e: ast.Compare, expected: Type | None, use: Mode) -> Type:
    return compare(cx, e)


def binop_type(cx: FnCtxt, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
    rules = unadvised(left, right)
    if rules is not None:
        return combined_opaque(rules, op, left, right, node)
    return value_binop_type(cx, op, left, right, node)


def value_binop_type(cx: FnCtxt, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
    pair = (node.left, node.right) if isinstance(node, ast.BinOp) else (None, None)
    require_value(cx, left, node, pair[0])
    require_value(cx, right, node, pair[1])
    rules = opaque_rules(left, right)
    if rules is not None and rules.advice:
        return combined_opaque(rules, op, left, right, node)
    return combined_type(cx, op, left, right, node)


def operand_first(cx: FnCtxt, op: ast.operator, node: ast.AST, left: Type, right: Type) -> Fix | None:
    joining = isinstance(op, ast.Add)
    if isinstance(node, ast.AugAssign):
        kept = left if left == FLOAT or (left == STR and joining) else None
        return changed_first(cx, node) if left == JSONV else typed_or_converted(cx, node.value, kept)
    if not isinstance(node, ast.BinOp):
        return None
    known, unknown = (right, node.left) if left == JSONV else (left, node.right)
    divided = isinstance(op, ast.Div) or known == FLOAT
    wanted = FLOAT if divided and known in (INT, FLOAT) else STR if known == STR and joining else None
    return typed_or_converted(cx, unknown, item_type_shown(cx, unknown) or wanted)


def widest(op: ast.operator, left: Type, right: Type, node: ast.AST, message: str) -> Type:
    if not isinstance(left, ListT | SetT | DictT) or isinstance(op, ast.BitAnd | ast.Sub) or fits(right, left):
        return left
    if not fits(left, right):
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message, help_only("give both sides one type of item"))
    return right


def stands_open(t: Type) -> Fix | None:
    advice = f"`{show(t)}` stands for every type; take a concrete type such as `int` in its place"
    return help_only(advice) if isinstance(t, ParamT) else None


def combined_type(cx: FnCtxt, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
    if (
        isinstance(op, ast.Mult)
        and INT in (left, right)
        and any(t in TEXTS or isinstance(t, ListT) for t in (left, right))
    ):
        return repeated(cx, right if left == INT else left, node)
    if isinstance(left, TupleT) and isinstance(right, TupleT) and isinstance(op, ast.Add):
        return copied_items(TupleT(left.elems + right.elems), node)
    message = f"unsupported operand types {show(left)} and {show(right)}"
    if JSONV in (left, right):
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, message, operand_first(cx, op, node, left, right))
    left = same_type(widest(op, left, right, node, message), right, COMBINED, node, message)
    if isinstance(left, ListT) and isinstance(op, ast.Add):
        return joined_lists(cx, left, node)
    if isinstance(left, SetT | DictT) and type(op) in (SET_OPERATORS if isinstance(left, SetT) else (ast.BitOr,)):
        return left if isinstance(left, SetT) else merged_dicts(cx, left, node)
    if left in NUMBERS and gives_float(op, node):
        return FLOAT
    if isinstance(op, OPERATORS.get(left, ())):
        return left
    raise error_at(
        node,
        Code.UNSUPPORTED_OPERATOR,
        f"unsupported operator for {show(left)}",
        stands_open(left) or counted_fix(node, left, right),
    )


def lend_operands(cx: FnCtxt, t: Type, node: ast.BinOp) -> None:
    node.left = read_as_lent(cx, node.left, t, Mode.READ)
    node.right = read_as_lent(cx, node.right, t, Mode.READ)


def made_new(cx: FnCtxt, side: ast.expr) -> bool:
    return isinstance(side, ast.List) or not (is_variable_place(cx, side) or lends(cx, side) or lent_value(cx, side))


def all_made(cx: FnCtxt, node: ast.BinOp) -> bool:
    return all(all(each_leaf(cx, side, partial(made_new, cx))) for side in (node.left, node.right))


def joined_lists(cx: FnCtxt, t: ListT, node: ast.AST) -> Type:
    if node in cx.only_read:
        return t
    if shared_items(t) and isinstance(node, ast.BinOp) and all_made(cx, node):
        parts: list[ast.expr] = [
            placed(ast.Starred(cx.bindings.copied(side), ast.Load()), side) for side in (node.left, node.right)
        ]
        return rewritten_call(cx, node, placed(ast.List(parts, ast.Load()), node))
    if not holds_any(t) or not isinstance(node, ast.BinOp):
        return copied_items(t, node, operation(node, "+"))
    lend_operands(cx, t, node)
    return t


def merged_dicts(cx: FnCtxt, t: DictT, node: ast.AST) -> Type:
    operands: list[ast.expr] = []
    if isinstance(node, ast.BinOp):
        lend_operands(cx, t, node)
        operands = [node.left, node.right]
    elif isinstance(node, ast.AugAssign):
        operands = [node.value]
    for operand in operands if shared_items(t) else []:
        if is_variable_place(cx, operand):
            copied_items(t, node, operation(node, "|"))
        cx.uses[operand] = Mode.OWN
    return t


def tested_number(cx: FnCtxt, e: ast.expr) -> bool:
    key = tested_key(cx, e)
    return key is not None and f"{key}{NUMBER}" in cx.narrowed and any_held(cx, e) == JSONV


def read_twice(e: ast.expr) -> bool:
    counted = isinstance(e, ast.Call) and named(e.func, ("int", "float", "len")) and not e.keywords
    return not any(map(impure, e.args if counted and isinstance(e, ast.Call) else [e]))


def compared_as(cx: FnCtxt, e: ast.Compare, key: str | None, kind: str) -> ast.expr:
    sides = [(s, read_again(cx, s)) for s in (e.left, *e.comparators)]
    left, *rest = [called(kind, [read], s) if path_key(cx, s) == key else read for s, read in sides]
    return placed(ast.Compare(left, e.ops, rest), e)


def number_compare(cx: FnCtxt, e: ast.Compare) -> Type | None:
    sides = [e.left, *e.comparators]
    number = next((s for s in sides if tested_number(cx, s)), None)
    if number is None or any(type(op) not in MIRRORED for op in e.ops) or not all(map(read_twice, sides)):
        return None
    key, test = path_key(cx, number), called("isinstance", [read_again(cx, number), loaded("float", e)], e)
    chosen = ast.IfExp(test, compared_as(cx, e, key, "float"), compared_as(cx, e, key, "int"))
    return tested_as(cx, e, placed(chosen, e))


def none_last(e: ast.Compare) -> ast.cmpop:
    kind, sides = NONE_TESTS.get(type(e.ops[0])), [e.left, e.comparators[0]]
    if kind is None or not any(map(is_none, sides)) or (compares_identity(e) and is_none(sides[1])):
        return e.ops[0]
    write_as(e, stands_for(placed(ast.Compare(e.left, e.ops, e.comparators), e)))
    e.left, e.comparators = (sides[0], sides[1:]) if is_none(sides[1]) else (sides[1], sides[:1])
    e.ops = [kind()]
    return e.ops[0]


def length_test(cx: FnCtxt, e: ast.Compare) -> Type | None:
    call, other = e.left, e.comparators[0]
    if not (calls_builtin(call, "len") and isinstance(e.ops[0], ast.Eq) and isinstance(other, ast.Constant)):
        return None
    t = base_type(cx, call.args[0]) if len(call.args) == 1 and is_variable_place(cx, call.args[0]) else None
    if not isinstance(t, TupleT):
        return None
    cx.enter.expr(cx, call, None, Mode.READ)
    answer = placed(ast.Constant(len(t.elems) == other.value), e)
    cx.enter.expr(cx, answer, None, Mode.READ)
    return rewrite_as(cx, e, Rewrite(answer))


def compare(cx: FnCtxt, e: ast.Compare) -> Type:
    numbers = number_compare(cx, e)
    if numbers is not None:
        return numbers
    if len(e.ops) != 1:
        return chained_compare(cx, e)
    typed = open_compare(cx, e) or type_test(cx, e) or length_test(cx, e)
    if typed is not None:
        return typed
    op = none_last(e)
    if isinstance(op, ast.Is | ast.IsNot):
        return none_test(cx, e)
    if compared_whole(cx, e) and base_type(cx, e.left) == OptT(JSONV):
        e.left = null_as_any(cx, e.left)
    if isinstance(op, ast.In | ast.NotIn):
        return membership(cx, e, isinstance(op, ast.NotIn))
    left, right = operand_pair(cx, e.left, e.comparators[0])
    if right == OptT(JSONV) and left != right and isinstance(op, ast.Eq | ast.NotEq):
        e.comparators[0] = null_as_any(cx, e.comparators[0])
        right = cx.enter.expr(cx, e.comparators[0], None, Mode.READ)
    if right == JSONV and left != JSONV and isinstance(op, ast.Eq | ast.NotEq):
        left = cx.enter.expr(cx, e.left, JSONV, Mode.READ)
    return ordering_type(cx, op, *as_one_shape(cx, e, left, right), e)


def shared_shape(left: Type, right: Type) -> Type | None:
    if left == right:
        return left
    optional = next((t for t in (left, right) if isinstance(t, OptT)), None)
    if optional is not None:
        return optional if {left, right} <= {optional, optional.inner, NONE} - {OptT(JSONV)} else None
    if isinstance(left, TupleT) and isinstance(right, TupleT):
        pairs = zip(left.elems, right.elems, strict=False)
        met = [t for t in (shared_shape(a, b) for a, b in pairs) if t is not None]
        return TupleT(tuple(met)) if len(met) == len(left.elems) == len(right.elems) else None
    whole, parts = (left, right) if isinstance(left, VarTupleT) else (right, left)
    fits = isinstance(whole, VarTupleT) and isinstance(parts, TupleT) and {*parts.elems} == {whole.elem}
    return whole if fits else None


def taken_apart(cx: FnCtxt, e: ast.expr, t: Type, shape: Type) -> ast.expr:
    if t == shape or not isinstance(t, TupleT) or not isinstance(shape, TupleT | VarTupleT):
        return e
    parts = e.elts if isinstance(e, ast.Tuple) else read_parts(cx, e, len(t.elems))
    wanted = shape.elems if isinstance(shape, TupleT) else (shape.elem,) * len(parts)
    held = [taken_apart(cx, part, p, w) for part, p, w in zip(parts, t.elems, wanted, strict=True)]
    return placed(ast.Tuple(held, ast.Load()), e)


def read_parts(cx: FnCtxt, e: ast.expr, count: int) -> list[ast.expr]:
    places = constants_at(range(count), e)
    reads = reads_of(cx, e, count)
    return [placed(ast.Subscript(whole, at, ast.Load()), e) for whole, at in zip(reads, places, strict=True)]


def as_one_shape(cx: FnCtxt, e: ast.Compare, left: Type, right: Type) -> tuple[Type, Type]:
    sides = ((e.left, left), (e.comparators[0], right))
    tuples = all(isinstance(t, TupleT | VarTupleT) for _, t in sides)
    shape = shared_shape(left, right) if tuples and left != right else None
    if shape is None or not all(isinstance(side, ast.Tuple) or immutable(t) for side, t in sides):
        return left, right
    e.left, e.comparators[0] = (taken_apart(cx, side, t, shape) for side, t in sides)
    return cx.enter.expr(cx, e.left, shape, Mode.READ), cx.enter.expr(cx, e.comparators[0], shape, Mode.READ)


def compared_whole(cx: FnCtxt, e: ast.Compare) -> bool:
    if not isinstance(e.left, ast.Name | ast.Attribute | ast.Subscript | ast.Call):
        return False
    op = e.ops[0]
    return isinstance(op, ast.Eq | ast.NotEq) or (isinstance(op, ast.In | ast.NotIn) and not item_by_item(cx, e))


def may_ask_key(cx: FnCtxt, e: ast.Compare) -> bool:
    called_method = method_call(e.comparators[0])
    is_view = called_method is not None and called_method[1].attr in ("keys", "values", "items")
    return not is_view and string_literal(e.left) is not None and not asked_early(cx, e.comparators[0])


def membership(cx: FnCtxt, e: ast.Compare, negate: bool) -> Type:
    counted = range_test(cx, e, negate)
    if counted is not None:
        return counted
    view = dict_view(cx, e.comparators[0])
    if may_ask_key(cx, e) and asks_key(cx, e, base_type(cx, e.comparators[0])):
        return none_test(cx, e)
    if view is not None and view[1].attr == "values" and not impure(e.left):
        held = cx.enter.expr(cx, view[1].value, None, Mode.READ)
        return found_by(cx, e, any_equal(cx, e, view[0], held), negate)
    if view is not None:
        e.comparators[0] = view[1].value if view[1].attr == "keys" else listed_argument(cx, view[0], "in")
    if item_by_item(cx, e):
        return each_compared(cx, e, negate)
    key = json_key(cx, e)
    return found_among(cx, e, negate) if key is None else tested_first(cx, e, key, negate)


def range_test(cx: FnCtxt, e: ast.Compare, negate: bool) -> Type | None:
    given = e.comparators[0]
    if not calls_builtin(given, "range") or not 1 <= len(given.args) <= 3 or starred(given.args) or given.keywords:
        return None
    if isinstance(base_type(cx, e.left), OptT):
        return tested_first(cx, e, e.left, negate)
    bounds = [*constants_at((0,), given), *given.args] if len(given.args) == 1 else [*given.args]
    steps = constants_at((1,), given) if len(bounds) == 2 else []
    call = called(IN_RANGE, [e.left, *bounds, *steps], e)
    write_as(call, e)
    for part in (e.left, *given.args):
        t = held_value(cx, part, cx.enter.expr(cx, part, INT, Mode.READ), INT)
        if t != INT:
            message = f"`in range(...)` compares int values, got {show(t)}"
            raise error_at(part, Code.UNSUPPORTED_OPERATOR, message, typed_first(cx, part, INT))
    cx.enter.expr(cx, call, BOOL, Mode.READ)
    return found_by(cx, e, call, negate)


def among_parts(cx: FnCtxt, e: ast.Compare, left: Type, parts: Sequence[Type]) -> Type:
    kinds = set(parts)
    return held_value(cx, e.left, left, kinds.pop()) if len(kinds) == 1 else left


def found_among(cx: FnCtxt, e: ast.Compare, negate: bool) -> Type:
    cx.pinned.add(e.comparators[0])
    if asked_early(cx, e.comparators[0]):
        cx.enter.expr(cx, e.left, None, Mode.READ)
        return BOOL
    left, right = operand_pair(cx, e.left, e.comparators[0], searched=True)
    if method_named(cx, right, "__contains__") is not None:
        return contained(cx, e, negate, right)
    if isinstance(right, ListT) and right.elem == left and has_equality(cx, left, e):
        return search_call(cx, e, negate)
    if right == ListT(JSONV) and not impure(e.left):
        return found_by(cx, e, any_equal(cx, e, e.comparators[0], right), negate)
    item = sought(right)
    if wrapped_by(left, item):
        left = cx.enter.coerce(cx, e.left, left, item, Mode.READ)
    elif item is not None:
        left = held_value(cx, e.left, left, item)
    if isinstance(left, OptT) and right not in TEXTS and contains(right, left.inner):
        return tested_first(cx, e, e.left, negate)
    elif parted(right):
        left = among_parts(cx, e, left, parts_of(right))
    if not contains(right, left):
        of_left = isinstance(left, OptT) and not isinstance(e.left, ast.Constant)
        raise error_at(
            e,
            Code.UNSUPPORTED_OPERATOR,
            "`in` takes a dict key, a substring, an int, str or bool in a list or tuple, "
            "or an int among floats or a float among ints; "
            f"got {show(left)} in {show(right)}",
            held_help(cx, *((e.left, left) if of_left else (e.comparators[0], right))),
        )
    return BOOL


def json_key(cx: FnCtxt, e: ast.Compare) -> ast.Call | None:
    if asked_early(cx, e.comparators[0]) or not compared_whole(cx, e):
        return None
    if cx.enter.expr(cx, e.left, None, Mode.READ) != JSONV:
        return None
    held = cx.enter.expr(cx, e.comparators[0], None, Mode.READ)
    kept = plain(held.key if isinstance(held, DictT) else held.elem) if isinstance(held, DictT | SetT) else None
    method = JSON_KEYS.get(kept) if kept is not None else None
    return None if method is None else operator_call(cx, e, method, [e.left], JSONV)[0]


def tested_as(cx: FnCtxt, e: ast.Compare, test: ast.expr, before: Sequence[ast.NamedExpr] = ()) -> Type:
    write_as(test, e)
    cx.enter.expr(cx, test, None, Mode.READ)
    return rewrite_as(cx, e, Rewrite(test, before=before))


def item_by_item(cx: FnCtxt, e: ast.Compare) -> bool:
    held = e.comparators[0]
    if not isinstance(held, ast.Tuple | ast.List | ast.Set) or impure(held):
        return False
    return any(is_none(i) or isinstance(variable_place(cx, i), OptT) for i in held.elts)


def each_compared(cx: FnCtxt, e: ast.Compare, negate: bool) -> Type:
    held = e.comparators[0]
    assert isinstance(held, ast.Tuple | ast.List | ast.Set)
    left_type = base_type(cx, e.left)
    may_be_none = left_type in (JSONV, NONE) or isinstance(left_type, OptT)
    items = [i for i in held.elts if may_be_none or not is_none(i)]
    if not items:
        one_answer(cx, e, cx.enter.expr(cx, e.left, None, Mode.READ), negate)
        return BOOL
    equal, same, joined_by = (ast.NotEq(), ast.IsNot(), ast.And()) if negate else (ast.Eq(), ast.Is(), ast.Or())
    tests: list[ast.expr] = [
        placed(ast.Compare(left, [same if is_none(item) else equal], [item]), e)
        for left, item in zip(reads_of(cx, e.left, len(items)), items, strict=True)
    ]
    call = placed(ast.BoolOp(joined_by, tests), e)
    return tested_as(cx, e, call)


KEPT_AS = "kept_as"


def worked_out(cx: FnCtxt, parts: list[ast.expr]) -> list[ast.NamedExpr]:
    names = [vars(part).setdefault(KEPT_AS, f"$t{cx.fresh()}") for part in parts]
    kept = [placed(ast.NamedExpr(store_name(name, part), part), part) for name, part in zip(names, parts, strict=True)]
    for part in kept:
        cx.enter.expr(cx, part, None, Mode.READ)
    return kept


def tested_first(cx: FnCtxt, e: ast.Compare, sought_for: ast.expr, negate: bool) -> Type:
    held, before = e.comparators[0], list[ast.NamedExpr]()
    bounds = held.args if calls_builtin(held, "range") else None
    if any(map(impure, [held] if bounds is None else bounds)):
        before = worked_out(cx, [sought_for, *([held] if bounds is None else bounds)])
        sought_for, *parts = [loaded(part.target.id, part.value) for part in before]
        held = parts[0] if bounds is None else called("range", [*parts], held)
    first, again = reads_of(cx, sought_for, 2)
    absent, none = ast.Is() if negate else ast.IsNot(), placed(ast.Constant(None), e.left)
    test = placed(ast.Compare(first, [absent], [none]), e)
    found = placed(ast.Compare(again, e.ops, [held]), e)
    call = placed(ast.BoolOp(ast.Or() if negate else ast.And(), [test, found]), e)
    return tested_as(cx, e, call, before)


def any_equal(cx: FnCtxt, e: ast.Compare, source: ast.expr, held: Type) -> ast.Call:
    taken = Taken(source, "in", source_text(source), Taking.READS)
    item, loop = comprehension_over(cx, source, held, "`in`", taken)
    equal = placed(ast.Compare(item, [ast.Eq()], [e.left]), e)
    call = called("any", [placed(ast.GeneratorExp(equal, [loop]), e)], e)
    write_as(call, e)
    cx.enter.expr(cx, call, None, Mode.READ)
    return call


def contained(cx: FnCtxt, e: ast.Compare, negate: bool, container: Type) -> Type:
    call, _ = operator_call(cx, e, "__contains__", [e.comparators[0], e.left], container)
    return found_by(cx, e, call, negate)


def found_by(cx: FnCtxt, e: ast.Compare, call: ast.Call, negate: bool) -> Type:
    cx.reflected.add(call)
    cx.rewrites[e] = Rewrite(call, negate=negate)
    return BOOL


def search_call(cx: FnCtxt, e: ast.Compare, negate: bool) -> Type:
    f = placed(ast.Attribute(e.comparators[0], "__contains__", ast.Load()), e)
    call = placed(ast.Call(f, [e.left], []), e)
    write_as(call, e)
    cx.calls[call], cx.arguments[call] = Intrinsic.LIST_HAS, [e.left]
    cx.types[call], cx.uses[call] = BOOL, Mode.OWN
    cx.receivers.add(call)
    return found_by(cx, e, call, negate)


def operand_pair(cx: FnCtxt, left: ast.expr, right: ast.expr, searched: bool = False) -> tuple[Type, Type]:
    if (isinstance(left, ast.List) and not left.elts) or empty_set(left):
        right_type = cx.enter.expr(cx, right, None, Mode.READ)
        return cx.enter.expr(cx, left, right_type, Mode.READ), right_type
    if isinstance(left, ast.Tuple) or (searched and is_none(left)):
        right_type = cx.enter.expr(cx, right, None, Mode.READ)
        hint = sought(right_type) if searched else right_type
        known = searched or isinstance(hint, VarTupleT)
        return cx.enter.expr(cx, left, hint if known else None, Mode.READ), right_type
    left_type = cx.enter.expr(cx, left, None, Mode.READ)
    text = plain(required_type(left_type)) if searched else None
    cx.hinted.add(right)
    read_as_base(cx, [right])
    right_type = cx.enter.expr(cx, right, text if text in TEXTS else plain(left_type), Mode.READ)
    if right_type == JSONV and any_held(cx, left) is not None:
        left_type = cx.enter.expr(cx, left, right_type, Mode.READ)
    if not searched and wrapped_by(left_type, right_type):
        left_type = cx.enter.coerce(cx, left, left_type, right_type, Mode.READ)
    return held_value(cx, left, left_type, right_type), held_value(cx, right, right_type, left_type)


def chained_compare(cx: FnCtxt, e: ast.Compare) -> Type:
    if any(isinstance(op, ast.In | ast.NotIn | ast.Is | ast.IsNot) for op in e.ops):
        raise error_at(
            e, Code.UNSUPPORTED_OPERATOR, "`in` and `is` cannot be chained", help_only("split the test with `and`")
        )
    refuse_chained(cx, [e.left, *e.comparators])
    sides = [(x, cx.enter.expr(cx, x, None, Mode.READ)) for x in [e.left, *e.comparators]]
    for op, left, right in zip(e.ops, sides, sides[1:], strict=False):
        held_sides(cx, op, left, right, e)
        ordering_type(cx, op, left[1], right[1], e)
    return BOOL


def order_method(cx: FnCtxt, op: ast.cmpop, t: Type) -> tuple[str | None, bool]:
    if isinstance(op, ast.NotEq) and method_named(cx, t, "__ne__") is not None:
        return "__ne__", False
    choices = ((COMPARING.get(type(op)), False), (MIRRORED.get(type(op)), True))
    return next((c for c in choices if c[0] is not None and method_named(cx, t, c[0])), (None, False))


def user_order(cx: FnCtxt, op: ast.cmpop, t: Type, e: ast.Compare) -> Type | None:
    name, swapped = order_method(cx, op, t)
    if name is None:
        if type(op) in MIRRORED and any(method_named(cx, t, m) is not None for m in MIRRORED.values()):
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"`{show(t)}` has no method for `{OPERATOR_SYMBOLS[type(op)]}`; CPython raises TypeError here",
                help_only("define the method, or compare with an operator the class defines"),
            )
        return None
    return order_call(cx, e, op, t, (name, swapped))


def mixed_order(cx: FnCtxt, op: ast.cmpop, left: Type, right: Type, e: ast.Compare) -> Type | None:
    sides = ((COMPARING.get(type(op)), left, right, False), (MIRRORED.get(type(op), "__eq__"), right, left, True))
    for name, t, other, swapped in sides if left != right else ():
        method = None if name is None else method_named(cx, t, name)
        if name is not None and method is not None and taking(cx, method, other) is not None:
            return order_call(cx, e, op, t, (name, swapped))
    return None


def order_call(cx: FnCtxt, e: ast.Compare, op: ast.cmpop, t: Type, chosen: tuple[str, bool]) -> Type:
    name, swapped = chosen
    if len(e.ops) != 1:
        raise error_at(
            e,
            Code.UNSUPPORTED_OPERATOR,
            f"a chained comparison of `{show(t)}` objects calls `{name}`, which would run twice",
        )
    if name == "__eq__":
        one_equality(cx, t, e)
    first, second = (e.comparators[0], e.left) if swapped else (e.left, e.comparators[0])
    call, _ = operator_call(cx, e, name, [first, second], t)
    if swapped:
        cx.reflected.add(call)
    cx.rewrites[e] = Rewrite(call, negate=isinstance(op, ast.NotEq) and name == "__eq__")
    return BOOL


def held_sides(cx: FnCtxt, op: ast.cmpop, left: Side, right: Side, e: ast.Compare) -> None:
    sides = (*left, right[0]), (*right, left[0])
    for side, t, other in sides if type(op) in MIRRORED else ():
        if isinstance(t, OptT):
            require_value(cx, t, side, side)
        if t == JSONV:
            text = f"`{source_text(side)}` is Any, which cannot be ordered before it has a type"
            raise error_at(e, Code.UNSUPPORTED_OPERATOR, text, ordered_first(cx, side, other))


def by_identity(cx: FnCtxt, plain: str, e: ast.Compare) -> CompileError:
    above = next((c for c in ancestry(cx.classes, plain)[1:] if shown_by_class(cx.funcs, cx.classes, c, "eq")), None)
    written = "remove `eq=False`" if cx.classes[plain].dataclass else "add `@dataclass`"
    text = f"`{plain}` objects compare by identity in CPython"
    if above is not None:
        text = f"CPython compares `{plain}` objects by the fields of `{above}` alone, whose `==` they inherit"
    return error_at(e, Code.UNSUPPORTED_OPERATOR, text, help_only(f"{written} to compare fields"))


def unordered(t: Type, e: ast.Compare) -> CompileError:
    if not isinstance(t, EnumT):
        return error_at(e, Code.UNSUPPORTED_OPERATOR, f"unsupported comparison for {show(t)}", stands_open(t))
    text = f"the members of `{t.name}` have no order, as in CPython"
    return error_at(e, Code.UNSUPPORTED_OPERATOR, text, help_only("compare their `.value`s"))


def ordering_type(cx: FnCtxt, op: ast.cmpop, left: Type, right: Type, e: ast.Compare) -> Type:
    if len(e.ops) == 1:
        held_sides(cx, op, (e.left, left), (e.comparators[0], right), e)
    rules = opaque_rules(left, right)
    if left != right and rules is not None and rules.meets:
        if not {left, right} & {*rules.meets}:
            raise error_at(e, Code.UNSUPPORTED_OPERATOR, f"cannot compare {show(left)} with {show(right)}")
        return BOOL
    mixed = mixed_order(cx, op, left, right, e)
    if mixed is not None:
        return mixed
    distinct_comparison(cx, left, right, e)
    left = compared_type(cx, left, right, e)
    reject_exception_compare(cx, e, left)
    user = user_order(cx, op, left, e)
    if user is not None:
        return user
    plain = plain_class(cx, left, e, "eq")
    if plain is not None:
        raise by_identity(cx, plain, e)
    if ordered(left) or isinstance(left, SetT) or (isinstance(op, ast.Eq | ast.NotEq) and left != NONE):
        return BOOL
    if isinstance(left, EnumT) and cx.enums[left.name].mixin:
        for side in (e.left, e.comparators[0]):
            held_value(cx, side, left)
        return BOOL
    raise unordered(left, e)


def missing_or_null(cx: FnCtxt, e: ast.Compare) -> ast.expr:
    key, held = path_key(cx, e.left), read_again(cx, e.left.target if isinstance(e.left, ast.NamedExpr) else e.left)
    missing = placed(ast.Compare(e.left, [ast.Is()], e.comparators), e)
    saved = dict(cx.narrowed)
    narrow(cx, {str(key): JSONV})
    null, _ = operator_call(cx, e, "$is_null", [held], JSONV)
    cx.narrowed = saved
    either = placed(ast.BoolOp(ast.Or(), [missing, null]), e)
    cx.types[missing] = cx.types[either] = BOOL
    return either


def flag_test(cx: FnCtxt, e: ast.Compare, wanted: bool | None) -> Type | None:
    t = None if wanted is None else cx.enter.expr(cx, e.left, None, Mode.READ)
    if t == BOOL:
        return cx.enter.expr(cx, e.comparators[0], None, Mode.READ)
    if t == OptT(JSONV):
        e.left = null_as_any(cx, e.left)
        cx.enter.expr(cx, e.left, None, Mode.READ)
    elif t != JSONV:
        return None
    call, _ = operator_call(cx, e, "$is_flag", [e.left, e.comparators[0]], JSONV)
    cx.rewrites[e] = Rewrite(call, negate=isinstance(e.ops[0], ast.IsNot))
    return BOOL


def flag_among(cx: FnCtxt, e: ast.Compare, wanted: bool | None) -> Type | None:
    t = None if wanted is None else base_type(cx, e.left)
    held = present(t)
    negate = isinstance(e.ops[0], ast.IsNot)
    if isinstance(t, OptT) and held == BOOL:
        tested_first(cx, e, e.left, negate)
    elif isinstance(held, UnionT) and BOOL in held.members:
        first, again = reads_of(cx, e.left, 2)
        kind = called("isinstance", [first, loaded("bool", e.left)], e)
        same = placed(ast.Compare(again, e.ops, e.comparators), e)
        kind = placed(ast.UnaryOp(ast.Not(), kind), e) if negate else kind
        tested_as(cx, e, placed(ast.BoolOp(ast.Or() if negate else ast.And(), [kind, same]), e))
    else:
        return None
    cx.instance_tests[e] = narrowing(cx, cx.rewrites[e].call)
    return BOOL


def same_member(cx: FnCtxt, e: ast.Compare, right: ast.expr) -> Type:
    left, other = operand_pair(cx, e.left, right)
    member = present(left)
    if isinstance(member, EnumT) and member == present(other):
        return ordering_type(cx, ast.Eq(), left, other, e)
    raise error_at(
        e,
        Code.UNSUPPORTED_OPERATOR,
        "`is` compares with None, like `x is None`, or two members of one enum",
        equal_instead(e, left, other),
    )


PLAIN_OPERANDS = (ast.Name, ast.Attribute, ast.Subscript, ast.Call, ast.Constant)


def equal_instead(e: ast.Compare, left: Type, right: Type) -> Fix:
    written = stands_for(e)
    parts = [written.left, *written.comparators] if isinstance(written, ast.Compare) else []
    plain_pair = len(parts) == 2 and all(isinstance(part, PLAIN_OPERANDS) for part in parts)
    if left != right or left not in (*NUMBERS, *TEXTS, BOOL) or not plain_pair:
        return help_only("compare the values with `==`, or a field that tells two objects apart, like `a.id == b.id`")
    symbol = "!=" if isinstance(e.ops[0], ast.IsNot) else "=="
    text = f"{source_text(parts[0])} {symbol} {source_text(parts[1])}"
    message = f"compare the values: `{text}`, which is also true of two equal values that Python keeps apart"
    return Fix(message, Applicability.UNSAFE, (replaced(e, text),))


def none_test(cx: FnCtxt, e: ast.Compare) -> Type:
    right = e.comparators[0]
    flag = flag_test(cx, e, bool_literal(right)) or flag_among(cx, e, bool_literal(right))
    if flag is not None:
        return flag
    if not is_none(right):
        return same_member(cx, e, right)
    t = unnarrowed(cx, e.left)
    if t == OptT(JSONV) and path_key(cx, e.left) is None:
        e.left = null_as_any(cx, e.left)
        t = cx.enter.expr(cx, e.left, None, Mode.READ)
    if t == JSONV:
        call, _ = operator_call(cx, e, "$is_null", [e.left], t)
        cx.rewrites[e] = Rewrite(call, negate=isinstance(e.ops[0], ast.IsNot))
        return BOOL
    if t == OptT(JSONV):
        cx.rewrites[e] = Rewrite(missing_or_null(cx, e), negate=isinstance(e.ops[0], ast.IsNot))
        return BOOL
    if not isinstance(t, OptT):
        one_answer(cx, e, t, isinstance(e.ops[0], ast.IsNot))
    return BOOL
