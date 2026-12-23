import math
import sys
from dataclasses import dataclass

from typethon.middle.format_spec import FormatField, field
from typethon.middle.program import Intrinsic
from typethon.middle.types import (
    BOOL,
    BYTES,
    DATE,
    DATETIME,
    EXCEPTION,
    FLOAT,
    INT,
    NUMBERS,
    STR,
    TIME,
    TIMEDELTA,
    ListT,
    OpaqueT,
    Prim,
    TupleT,
    Type,
    printable,
)

REDUCIBLE: dict[str, tuple[Prim, ...]] = {
    "min": (INT, FLOAT, STR),
    "max": (INT, FLOAT, STR),
    "sum": NUMBERS,
    "any": (BOOL,),
    "all": (BOOL,),
}

ORDERED_TEMPORALS = (DATE, TIME, DATETIME, TIMEDELTA)
C_INT_CHR = sys.version_info < (3, 13)
MATH_ROUNDING = {"floor", "ceil", "trunc"}
MATH_CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf, "nan": math.nan}
MATH_ALGORITHM = "v311" if sys.version_info < (3, 12) else "v312"
FLOAT_UNARY = ("sqrt", "sin", "cos", "exp", "log", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh")
FLOAT_UNARY += ("log2", "log10", "log1p", "expm1", "fabs", "cbrt", "exp2", "erf", "erfc")
FLOAT_BINARY = ("atan2", "copysign", "fmod", "pow")
PREDICATES = ("isnan", "isinf", "isfinite")
STR_PREDICATES = (
    "isalpha",
    "isdigit",
    "isdecimal",
    "isalnum",
    "isnumeric",
    "isspace",
    "islower",
    "isupper",
    "istitle",
    "isidentifier",
    "isprintable",
    "isascii",
)
STR_CASES = ("upper", "lower", "title", "capitalize", "swapcase", "casefold")
UNICODE_METHODS = (*(p for p in STR_PREDICATES if p != "isascii"), *STR_CASES)


def shown(intrinsic: Intrinsic, t: Type) -> bool:
    return intrinsic in (Intrinsic.STR, Intrinsic.REPR) and printable(t) and conversion(intrinsic, t) is None


@dataclass(frozen=True)
class MathCall:
    c: str
    result: Type
    floats: bool
    ints: tuple[int, ...] = ()


MATH_CALLS: dict[tuple[str, int], MathCall] = {
    **{(name, 1): MathCall(f"{name}({{0}})", FLOAT, True) for name in FLOAT_UNARY},
    **{(name, 1): MathCall(f"tt_{name}({{0}})", FLOAT, True) for name in ("degrees", "radians")},
    **{(name, 2): MathCall(f"{name}({{0}}, {{1}})", FLOAT, True) for name in FLOAT_BINARY},
    ("log", 2): MathCall("(log({0}) / log({1}))", FLOAT, True),
    **{(name, 1): MathCall(f"({name}({{0}}) != 0)", BOOL, True) for name in PREDICATES},
    ("ulp", 1): MathCall("tt_ulp({0})", FLOAT, True),
    ("nextafter", 2): MathCall("nextafter({0}, {1})", FLOAT, True),
    ("remainder", 2): MathCall("remainder({0}, {1})", FLOAT, True),
    ("ldexp", 2): MathCall("tt_ldexp({0}, {1})", FLOAT, True, (1,)),
    ("modf", 1): MathCall("(({result}){{tt_modf_frac({0}), trunc({0})}})", TupleT((FLOAT, FLOAT)), True),
    ("frexp", 1): MathCall("(({result}){{tt_frexp_mant({0}), tt_frexp_exp({0})}})", TupleT((FLOAT, INT)), True),
    ("gcd", 0): MathCall("INT64_C(0)", INT, False),
    ("lcm", 0): MathCall("INT64_C(1)", INT, False),
    ("gcd", 1): MathCall("tt_gcd({0}, 0, {line})", INT, False),
    ("lcm", 1): MathCall("tt_lcm({0}, 1, {line})", INT, False),
    ("isclose", 4): MathCall("tt_isclose({0}, {1}, {2}, {3}, {line})", BOOL, True),
    ("gcd", 2): MathCall("tt_gcd({0}, {1}, {line})", INT, False),
    ("lcm", 2): MathCall("tt_lcm({0}, {1}, {line})", INT, False),
    ("isqrt", 1): MathCall("tt_isqrt({0}, {line})", INT, False),
    ("factorial", 1): MathCall("tt_factorial({0}, {line})", INT, False),
    ("perm", 1): MathCall("tt_factorial({0}, {line})", INT, False),
    ("perm", 2): MathCall("tt_perm({0}, {1}, {line})", INT, False),
    ("comb", 2): MathCall("tt_comb({0}, {1}, {line})", INT, False),
}
MATH_ARITIES = {name: tuple(n for key, n in MATH_CALLS if key == name) for name, _ in MATH_CALLS}


@dataclass(frozen=True)
class Conversion:
    result: Type
    c: str | FormatField
    guard: str | None = None


CONVERSIONS: dict[tuple[Intrinsic, *tuple[Type, ...]], Conversion] = {
    (Intrinsic.STR, STR): Conversion(STR, "tt_copy_str({0})"),
    (Intrinsic.STR, EXCEPTION): Conversion(STR, "tt_exception_str({0})"),
    **{
        (intrinsic, t): Conversion(STR, f"tt_str_from_{t.name}({{0}})")
        for intrinsic in (Intrinsic.STR, Intrinsic.REPR)
        for t in (INT, FLOAT, BOOL)
    },
    **{(Intrinsic.INT, t): Conversion(INT, f"tt_{t.name}_to_int({{0}}, 10, {{line}})") for t in (STR, BYTES)},
    **{(Intrinsic.INT, t, INT): Conversion(INT, f"tt_{t.name}_to_int({{0}}, {{1}}, {{line}})") for t in (STR, BYTES)},
    **{(Intrinsic.FLOAT, t): Conversion(FLOAT, f"tt_{t.name}_to_float({{0}}, {{line}})") for t in (STR, BYTES)},
    (Intrinsic.INT, FLOAT): Conversion(INT, "tt_float_to_int({0}, {line})"),
    (Intrinsic.INT, INT): Conversion(INT, "((int64_t)({0}))"),
    (Intrinsic.INT, BOOL): Conversion(INT, "((int64_t)({0}))"),
    (Intrinsic.FLOAT, INT): Conversion(FLOAT, "((double)({0}))"),
    (Intrinsic.FLOAT, FLOAT): Conversion(FLOAT, "{0}"),
    (Intrinsic.ABS, INT): Conversion(INT, "tt_abs_int({0})", "USub"),
    (Intrinsic.ABS, FLOAT): Conversion(FLOAT, "fabs({0})"),
    (Intrinsic.CHR, INT): Conversion(STR, f"tt_chr({{0}}, {str(C_INT_CHR).lower()}, {{line}})"),
    (Intrinsic.ORD, STR): Conversion(INT, "tt_ord({0}, {line})"),
    (Intrinsic.BYTES, INT): Conversion(BYTES, "tt_bytes_zeros({0}, {line})"),
    (Intrinsic.BYTES, BYTES): Conversion(BYTES, "tt_copy_bytes({0})"),
    (Intrinsic.BYTES, ListT(INT)): Conversion(BYTES, "tt_bytes_of_ints(({0})->data, ({0})->len, {line})"),
    (Intrinsic.ROUND, INT): Conversion(INT, "{0}"),
    (Intrinsic.ROUND, INT, INT): Conversion(INT, "tt_round_int({0}, {1}, {line})"),
    (Intrinsic.ROUND, FLOAT): Conversion(INT, "tt_float_to_int(rint({0}), {line})"),
    (Intrinsic.ROUND, FLOAT, INT): Conversion(FLOAT, "tt_round_digits({0}, {1}, {line})"),
    **{(Intrinsic(name), INT): Conversion(INT, "{0}") for name in ("floor", "ceil", "trunc")},
    **{
        (Intrinsic(name), FLOAT): Conversion(INT, f"tt_float_to_int({name}({{0}}), {{line}})")
        for name in ("floor", "ceil", "trunc")
    },
    **{
        (Intrinsic(name), INT): Conversion(STR, field(INT, False, f"#{code}"))
        for name, code in (("hex", "x"), ("bin", "b"), ("oct", "o"))
    },
    (Intrinsic.HASH, INT): Conversion(INT, "tt_pyhash_int({0})"),
    (Intrinsic.HASH, BOOL): Conversion(INT, "((int64_t)({0}))"),
    (Intrinsic.HASH, FLOAT): Conversion(INT, "tt_pyhash_float({0})"),
    (Intrinsic.AS_INTEGER_RATIO, INT): Conversion(TupleT((INT, INT)), "(({result}){{{0}, 1}})"),
    (Intrinsic.AS_INTEGER_RATIO, FLOAT): Conversion(
        TupleT((INT, INT)), "(({result}){{tt_ratio_num({0}, {line}), tt_ratio_den({0})}})"
    ),
    **{(Intrinsic.BOOL, t): Conversion(BOOL, "(({0}) != 0)") for t in NUMBERS},
    (Intrinsic.BOOL, BOOL): Conversion(BOOL, "{0}"),
    **{
        (Intrinsic(name), t, t): Conversion(t, f"tt_{name}_{t.name}({{0}}, {{1}})")
        for name in ("min", "max")
        for t in REDUCIBLE[name]
    },
    (Intrinsic.ABS, TIMEDELTA): Conversion(TIMEDELTA, "tt_dt_abs_timedelta({0}, {line})"),
    **{
        (Intrinsic(name), t, t): Conversion(t, f"tt_dt_{name}_{t.name}({{0}}, {{1}}, {{line}})")
        for name in ("min", "max")
        for t in ORDERED_TEMPORALS
    },
    (Intrinsic.DIVMOD, INT, INT): Conversion(
        TupleT((INT, INT)), "(({result}){{tt_floordiv({0}, {1}), tt_mod({0}, {1})}})", "FloorDiv"
    ),
    (Intrinsic.DIVMOD, FLOAT, FLOAT): Conversion(
        TupleT((FLOAT, FLOAT)), "(({result}){{tt_ffloordiv({0}, {1}), tt_fmod({0}, {1})}})"
    ),
}
PAIRED = {key[0].value for key in CONVERSIONS if len(key) == 3}
FOLDS = ("min", "max", "sum")


def conversion(target: object, t: Type, *others: Type) -> Conversion | None:
    if not isinstance(t, OpaqueT):
        return CONVERSIONS.get((target, t, *others)) if isinstance(target, Intrinsic) else None
    step = t.rules.conversion(target.value, others) if isinstance(target, Intrinsic) else None
    return None if step is None else Conversion(*step)
