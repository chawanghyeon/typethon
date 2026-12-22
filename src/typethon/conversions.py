import sys
from dataclasses import dataclass

from typethon.format_spec import FormatField, field
from typethon.program import Intrinsic
from typethon.types import BOOL, EXCEPTION, FLOAT, INT, NUMBERS, STR, Prim, TupleT, Type, printable

REDUCIBLE: dict[str, tuple[Prim, ...]] = {
    "min": (INT, FLOAT, STR),
    "max": (INT, FLOAT, STR),
    "sum": NUMBERS,
    "any": (BOOL,),
    "all": (BOOL,),
}

C_INT_CHR = sys.version_info < (3, 13)
MATH_FUNCS = {"sqrt", "sin", "cos", "exp", "log"}
MATH_ROUNDING = {"floor", "ceil"}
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
    return intrinsic in (Intrinsic.STR, Intrinsic.REPR) and printable(t) and (intrinsic, t) not in CONVERSIONS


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
    (Intrinsic.INT, STR): Conversion(INT, "tt_str_to_int({0}, 10, {line})"),
    (Intrinsic.INT, STR, INT): Conversion(INT, "tt_str_to_int({0}, {1}, {line})"),
    (Intrinsic.INT, FLOAT): Conversion(INT, "tt_float_to_int({0}, {line})"),
    (Intrinsic.INT, INT): Conversion(INT, "((int64_t)({0}))"),
    (Intrinsic.INT, BOOL): Conversion(INT, "((int64_t)({0}))"),
    (Intrinsic.FLOAT, INT): Conversion(FLOAT, "((double)({0}))"),
    (Intrinsic.FLOAT, FLOAT): Conversion(FLOAT, "{0}"),
    (Intrinsic.FLOAT, STR): Conversion(FLOAT, "tt_str_to_float({0}, {line})"),
    (Intrinsic.ABS, INT): Conversion(INT, "tt_abs_int({0})", "USub"),
    (Intrinsic.ABS, FLOAT): Conversion(FLOAT, "fabs({0})"),
    (Intrinsic.CHR, INT): Conversion(STR, f"tt_chr({{0}}, {str(C_INT_CHR).lower()}, {{line}})"),
    (Intrinsic.ORD, STR): Conversion(INT, "tt_ord({0}, {line})"),
    (Intrinsic.ROUND, INT): Conversion(INT, "{0}"),
    (Intrinsic.ROUND, FLOAT): Conversion(INT, "tt_float_to_int(rint({0}), {line})"),
    (Intrinsic.ROUND, FLOAT, INT): Conversion(FLOAT, "tt_round_digits({0}, {1}, {line})"),
    **{(Intrinsic(name), INT): Conversion(INT, "{0}") for name in ("floor", "ceil")},
    **{
        (Intrinsic(name), FLOAT): Conversion(INT, f"tt_float_to_int({name}({{0}}), {{line}})")
        for name in ("floor", "ceil")
    },
    **{
        (Intrinsic(name), INT): Conversion(STR, field(INT, False, f"#{code}"))
        for name, code in (("hex", "x"), ("bin", "b"), ("oct", "o"))
    },
    **{(Intrinsic.BOOL, t): Conversion(BOOL, "(({0}) != 0)") for t in NUMBERS},
    (Intrinsic.BOOL, BOOL): Conversion(BOOL, "{0}"),
    **{
        (Intrinsic(name), t, t): Conversion(t, f"tt_{name}_{t.name}({{0}}, {{1}})")
        for name in ("min", "max")
        for t in REDUCIBLE[name]
    },
    (Intrinsic.DIVMOD, INT, INT): Conversion(
        TupleT((INT, INT)), "(({result}){{tt_floordiv({0}, {1}), tt_mod({0}, {1})}})", "FloorDiv"
    ),
    (Intrinsic.DIVMOD, FLOAT, FLOAT): Conversion(
        TupleT((FLOAT, FLOAT)), "(({result}){{tt_ffloordiv({0}, {1}), tt_fmod({0}, {1})}})"
    ),
}
