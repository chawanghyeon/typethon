import ast
from collections.abc import Callable, Mapping
from decimal import Decimal
from functools import partial

from typethon.program import Intrinsic
from typethon.types import BOOL, DECIMAL, FLOAT, INT, STR, UUID, Type

ROUNDING = {
    "ROUND_HALF_EVEN": 0,
    "ROUND_HALF_UP": 1,
    "ROUND_HALF_DOWN": 2,
    "ROUND_DOWN": 3,
    "ROUND_UP": 4,
    "ROUND_CEILING": 5,
    "ROUND_FLOOR": 6,
    "ROUND_05UP": 7,
}
NAMESPACES = {"NAMESPACE_DNS": 0, "NAMESPACE_URL": 1, "NAMESPACE_OID": 2, "NAMESPACE_X500": 3}
DECIMAL_EXCEPTIONS = ("DecimalException", "InvalidOperation", "DivisionByZero", "Overflow")
DECIMAL_IMPORTS = {("decimal", name) for name in ("Decimal", *DECIMAL_EXCEPTIONS, *ROUNDING)}
DECIMAL_IMPORTS |= {("uuid", name) for name in ("UUID", "uuid4", "uuid5", *NAMESPACES)}
DECIMAL_NAMES = {name for _, name in DECIMAL_IMPORTS}
DIGIT_CALLS = {"_model_digits": Intrinsic.DEC_DIGITS, "_model_places": Intrinsic.DEC_PLACES}
NATIVE_CALLS = {"Decimal", "UUID", "uuid4", "uuid5", *DIGIT_CALLS}
NATIVE_VALUES = {"Decimal": DECIMAL, "UUID": UUID}

BINARY: dict[type[ast.operator], Intrinsic] = {
    ast.Add: Intrinsic.DEC_ADD,
    ast.Sub: Intrinsic.DEC_SUB,
    ast.Mult: Intrinsic.DEC_MUL,
    ast.Div: Intrinsic.DEC_DIV,
    ast.FloorDiv: Intrinsic.DEC_FLOORDIV,
    ast.Mod: Intrinsic.DEC_MOD,
    ast.Pow: Intrinsic.DEC_POW,
}
UNARY: dict[type[ast.unaryop], Intrinsic] = {ast.USub: Intrinsic.DEC_NEG, ast.UAdd: Intrinsic.DEC_POS}
METHODS: dict[str, tuple[Intrinsic, Type]] = {
    "normalize": (Intrinsic.NORMALIZE, DECIMAL),
    "to_integral_value": (Intrinsic.TO_INTEGRAL, DECIMAL),
    "adjusted": (Intrinsic.ADJUSTED, INT),
    "is_nan": (Intrinsic.IS_NAN, BOOL),
    "is_finite": (Intrinsic.IS_FINITE, BOOL),
    "is_infinite": (Intrinsic.IS_INFINITE, BOOL),
    "is_zero": (Intrinsic.IS_ZERO, BOOL),
    "is_signed": (Intrinsic.IS_SIGNED, BOOL),
}
DIRECT = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}
FLIPPED = {"Lt": "TT_GT", "LtE": "TT_GE", "Gt": "TT_LT", "GtE": "TT_LE"}


def decimal_type(op: ast.operator, left: Type, right: Type) -> Type | None:
    if type(op) not in BINARY or not {left, right} <= {DECIMAL, INT}:
        return None
    if isinstance(op, ast.Pow):
        return DECIMAL if (left, right) == (DECIMAL, INT) else None
    return DECIMAL


def decimal_comparable(left: Type, right: Type) -> bool:
    return DECIMAL in (left, right) and {left, right} <= {DECIMAL, INT, FLOAT}


def decimal_arg(t: Type, arg: str) -> str:
    return arg if t == DECIMAL else f"(tt_Decimal[]){{tt_dec_from_int({arg})}}"


def binary_call(name: str, types: list[Type], args: list[str], line: int) -> str:
    if name == "pow":
        return f"tt_dec_pow({args[0]}, {args[1]}, {line})"
    a, b = (decimal_arg(t, x) for t, x in zip(types, args, strict=True))
    return f"tt_dec_{name}({a}, {b}, {line})"


def compared(op: str, order: str, equal: str, orders: Mapping[str, str]) -> str:
    if op in orders:
        return f"{order}, {orders[op]})"
    return equal if op == "Eq" else f"(!{equal})"


def comparison(op: str, t: Type, right_type: Type, left: str, right: str) -> str | None:
    if op in ("In", "NotIn"):
        return None
    if t == right_type and t in (DECIMAL, UUID):
        name = "UUID" if t == UUID else "Decimal"
        a, b = (f"&({x})" if t == UUID else x for x in (left, right))
        return compared(op, f"tt_cmp_{name}({a}, {b}", f"tt_eq_{name}({a}, {b})", DIRECT)
    if not decimal_comparable(t, right_type):
        return None
    first = t == DECIMAL
    kind = "int" if (right_type if first else t) == INT else "float"
    dec, other = (left, right)[:: 1 if first else -1]
    orders = DIRECT if first else FLIPPED
    return compared(op, f"tt_dec_cmp_{kind}({dec}, {other}", f"tt_dec_eq_{kind}({dec}, {other})", orders)


DECIMAL_CONVERSIONS: dict[tuple[Intrinsic, *tuple[Type, ...]], tuple[Type, str]] = {
    (Intrinsic.DECIMAL, STR): (DECIMAL, "tt_dec_from_str({0}, {line})"),
    (Intrinsic.DECIMAL, INT): (DECIMAL, "tt_dec_from_int({0})"),
    (Intrinsic.DECIMAL, FLOAT): (DECIMAL, "tt_dec_from_float({0})"),
    (Intrinsic.DECIMAL, DECIMAL): (DECIMAL, "tt_copy_Decimal({0})"),
    (Intrinsic.STR, DECIMAL): (STR, "tt_dec_str({0})"),
    (Intrinsic.REPR, DECIMAL): (STR, "tt_dec_repr({0})"),
    (Intrinsic.INT, DECIMAL): (INT, "tt_dec_to_int({0}, {line})"),
    (Intrinsic.FLOAT, DECIMAL): (FLOAT, "tt_dec_to_float({0}, {line})"),
    (Intrinsic.ABS, DECIMAL): (DECIMAL, "tt_dec_abs({0}, {line})"),
    (Intrinsic.ROUND, DECIMAL): (INT, "tt_dec_round_to_int({0}, {line})"),
    (Intrinsic.ROUND, DECIMAL, INT): (DECIMAL, "tt_dec_round({0}, {1}, {line})"),
    (Intrinsic.BOOL, DECIMAL): (BOOL, "tt_dec_truth({0})"),
    (Intrinsic.UUID, STR): (UUID, "tt_uuid_from_str({0}, {line})"),
    (Intrinsic.STR, UUID): (STR, "tt_uuid_str({0})"),
    (Intrinsic.REPR, UUID): (STR, "tt_uuid_repr({0})"),
    (Intrinsic.UUID_HEX, UUID): (STR, "tt_uuid_hex({0})"),
    (Intrinsic.UUID5, UUID, STR): (UUID, "tt_uuid5({0}, {1})"),
    (Intrinsic.UUID5_NAMESPACE, INT, STR): (UUID, "tt_uuid5(tt_uuid_namespace({0}), {1})"),
}

Render = str | Callable[[list[Type], list[str], int], str]
NATIVE_RENDERS: dict[Intrinsic, Render] = {
    Intrinsic.UUID4: lambda types, args, line: f"tt_uuid4({line})",
    Intrinsic.QUANTIZE: "tt_dec_quantize({0}, {1}, {2}, {line})",
    Intrinsic.NORMALIZE: "tt_dec_normalize({0}, {line})",
    Intrinsic.TO_INTEGRAL: "tt_dec_integral({0}, {line})",
    Intrinsic.ADJUSTED: "tt_dec_adjusted({0})",
    Intrinsic.IS_NAN: "(({0})->kind >= TT_DEC_NAN)",
    Intrinsic.IS_FINITE: "(({0})->kind == TT_DEC_FINITE)",
    Intrinsic.IS_INFINITE: "(({0})->kind == TT_DEC_INF)",
    Intrinsic.IS_ZERO: "tt_dec_is_zero({0})",
    Intrinsic.IS_SIGNED: "(({0})->sign != 0)",
    Intrinsic.DEC_DIGITS: "tt_dec_digit_count({0})",
    Intrinsic.DEC_PLACES: "tt_dec_place_count({0})",
    Intrinsic.DEC_NEG: "tt_dec_neg({0}, {line})",
    Intrinsic.DEC_POS: "tt_dec_pos({0}, {line})",
    **{op_intrinsic: partial(binary_call, op_intrinsic.value.removeprefix("dec_")) for op_intrinsic in BINARY.values()},
}


def decimal_text(v: int | float) -> str:
    return str(Decimal(str(v)))


def decimal_bound(v: int | float | None) -> str:
    return "NULL" if v is None else f'"{decimal_text(v)}"'
