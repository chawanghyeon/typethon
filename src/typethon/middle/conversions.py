import sys
from dataclasses import dataclass

from typethon.middle.format_spec import FormatField, field
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    NUMBERS,
    STR,
    EnumT,
    FrozenSetT,
    ListT,
    OpaqueT,
    Prim,
    TupleT,
    Type,
    VarTupleT,
    class_number,
    extreme_item,
    hashable,
    is_copy,
    printable,
)

REDUCIBLE: dict[str, tuple[Prim, ...]] = {
    "sum": NUMBERS,
    "any": (BOOL,),
    "all": (BOOL,),
}

C_INT_CHR = sys.version_info < (3, 13)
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
    (Intrinsic.FLOAT, BOOL): Conversion(FLOAT, "((double)({0}))"),
    (Intrinsic.FLOAT, FLOAT): Conversion(FLOAT, "{0}"),
    (Intrinsic.ABS, INT): Conversion(INT, "tt_abs_int({0})", "USub"),
    (Intrinsic.ABS, FLOAT): Conversion(FLOAT, "fabs({0})"),
    (Intrinsic.CHR, INT): Conversion(STR, f"tt_chr({{0}}, {str(C_INT_CHR).lower()}, {{line}})"),
    (Intrinsic.ORD, STR): Conversion(INT, "tt_ord({0}, {line})"),
    (Intrinsic.ORD, BYTES): Conversion(INT, "tt_ord_bytes({0}, {line})"),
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
        for t in (INT, FLOAT, STR)
    },
    (Intrinsic.DIVMOD, INT, INT): Conversion(
        TupleT((INT, INT)), "(({result}){{tt_floordiv({0}, {1}), tt_mod({0}, {1})}})", "FloorDiv"
    ),
    (Intrinsic.DIVMOD, FLOAT, FLOAT): Conversion(
        TupleT((FLOAT, FLOAT)), "(({result}){{tt_ffloordiv({0}, {1}), tt_fmod({0}, {1})}})"
    ),
}
PAIRED = {key[0].value for key in CONVERSIONS if len(key) == 3}
EXTREMES = (Intrinsic.MIN, Intrinsic.MAX)


def hashed_whole(t: Type) -> bool:
    return t in (STR, BYTES) or (isinstance(t, TupleT | VarTupleT | FrozenSetT) and hashable(t))


def conversion(target: object, t: Type, *others: Type) -> Conversion | None:
    by_order = class_number(t) or (isinstance(t, TupleT | EnumT) and extreme_item(t))
    if by_order and isinstance(target, Intrinsic) and target in EXTREMES and others == (t,):
        return Conversion(t, f"tt_{target.value}_{{name}}({{0}}, {{1}})")
    if target is Intrinsic.HASH and hashed_whole(t):
        whole = "tt_pyhash_{held}(&{0})" if is_copy(t) else "tt_pyhash_{held}({0})"
        return Conversion(INT, "(int64_t)tt_hash_{held}({0})" if t in (STR, BYTES) else whole)
    if not isinstance(t, OpaqueT):
        return CONVERSIONS.get((target, t, *others)) if isinstance(target, Intrinsic) else None
    step = t.rules.conversion(target.value, others) if isinstance(target, Intrinsic) else None
    return None if step is None else Conversion(*step)
