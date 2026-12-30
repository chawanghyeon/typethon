import ast
from collections.abc import Mapping
from decimal import Decimal

from typethon.middle.types import FLOAT, INT, STR, Bound, JsonRules, OpaqueRules, OpaqueT, PythonTwin, Step, Type

BINARY: dict[type[ast.operator], str] = {
    ast.Add: "tt_add_Decimal",
    ast.Sub: "tt_dec_sub",
    ast.Mult: "tt_dec_mul",
    ast.Div: "tt_dec_div",
    ast.FloorDiv: "tt_dec_floordiv",
    ast.Mod: "tt_dec_mod",
    ast.Pow: "tt_dec_pow",
}
UNARY: dict[type[ast.unaryop], str] = {ast.USub: "tt_dec_neg({0}, {line})", ast.UAdd: "tt_dec_pos({0}, {line})"}
DIRECT = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}
FLIPPED = {"Lt": "TT_GT", "LtE": "TT_GE", "Gt": "TT_LT", "GtE": "TT_LE"}
BOUNDS = ("gt", "ge", "lt", "le", "multiple_of")
SIZES = {"max_digits": "digits", "decimal_places": "places"}


def operand(t: Type, at: int) -> str:
    return f"{{{at}}}" if t == DECIMAL else f"(tt_Decimal[]){{{{tt_dec_from_int({{{at}}})}}}}"


def binary(op: ast.operator, left: Type, right: Type) -> Step | None:
    if type(op) not in BINARY or not {left, right} <= {DECIMAL, INT}:
        return None
    if isinstance(op, ast.Pow):
        return (DECIMAL, "tt_dec_pow({0}, {1}, {line})") if (left, right) == (DECIMAL, INT) else None
    return DECIMAL, f"{BINARY[type(op)]}({operand(left, 0)}, {operand(right, 1)}, {{line}})"


def unary(op: ast.unaryop) -> Step | None:
    return (DECIMAL, UNARY[type(op)]) if type(op) in UNARY else None


def compared(op: str, order: str, equal: str, orders: Mapping[str, str]) -> str:
    if op in orders:
        return f"{order}, {orders[op]})"
    return equal if op == "Eq" else f"(!{equal})"


def order(op: str, left: Type, right: Type, a: str, b: str) -> str | None:
    if left == right:
        return compared(op, f"tt_cmp_Decimal({a}, {b}", f"tt_eq_Decimal({a}, {b})", DIRECT)
    first = left == DECIMAL
    kind = "int" if (right if first else left) == INT else "float"
    held, other = (a, b)[:: 1 if first else -1]
    orders = DIRECT if first else FLIPPED
    return compared(op, f"tt_dec_cmp_{kind}({held}, {other}", f"tt_eq_Decimal_{kind}({held}, {other})", orders)


def decimal_text(v: Bound) -> str:
    return str(Decimal(str(v)))


def plain_number(v: Bound) -> str:
    number = Decimal(decimal_text(v))
    return str(int(number)) if int(number.as_tuple().exponent) >= 0 else repr(float(number))


def check(limits: Mapping[str, Bound | None]) -> str:
    held = {k.partition("_")[0]: v for k in BOUNDS if (v := limits[k]) is not None}
    parts = [f'.{k} = {{"{decimal_text(v)}", "{plain_number(v)}"}}' for k, v in held.items()]
    parts += [f".{name} = {-1 if (v := limits[k]) is None else v}" for k, name in SIZES.items()]
    return f"static const tt_dec_cons k = {{{', '.join(parts)}}}; return tt_dec_check(&k, v, node, e, loc);"


DECIMAL = OpaqueT(
    "Decimal",
    OpaqueRules(
        number=True,
        binary=binary,
        advice="a Decimal combines with a Decimal or an int; `**` takes an int exponent",
        unary=unary,
        meets=(INT, FLOAT),
        order=order,
        conversion=lambda name, others: CONVERSIONS.get((name, others)),
        qualified="decimal.Decimal",
        shown="tt_dec_fmt({0}, {type}, {prec}, '{sign}', {alt}, {zeros}, {line})",
        json=JsonRules("json/decimal_json.h", (*BOUNDS, *SIZES), check, bounds=(int, float, Decimal)),
        twin=PythonTwin("decimal", "Decimal", header="numbers/decimal_python.h"),
    ),
)
CONVERSIONS: dict[tuple[str, tuple[Type, ...]], Step] = {
    ("str", ()): (STR, "tt_dec_str({0})"),
    ("repr", ()): (STR, "tt_dec_repr({0})"),
    ("int", ()): (INT, "tt_dec_to_int({0}, {line})"),
    ("float", ()): (FLOAT, "tt_dec_to_float({0}, {line})"),
    ("abs", ()): (DECIMAL, "tt_dec_abs({0}, {line})"),
    ("round", ()): (INT, "tt_dec_round_to_int({0}, {line})"),
    ("round", (INT,)): (DECIMAL, "tt_dec_round({0}, {1}, {line})"),
    ("min", (DECIMAL,)): (DECIMAL, "tt_min_Decimal({0}, {1})"),
    ("max", (DECIMAL,)): (DECIMAL, "tt_max_Decimal({0}, {1})"),
}
