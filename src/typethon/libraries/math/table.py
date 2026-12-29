from dataclasses import dataclass

from typethon.middle.types import BOOL, FLOAT, INT, TupleT, Type

FLOAT_UNARY = ("sqrt", "sin", "cos", "exp", "log", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh")
FLOAT_UNARY += ("asinh", "acosh", "atanh")
FLOAT_UNARY += ("log2", "log10", "log1p", "expm1", "fabs", "cbrt", "exp2", "erf", "erfc")
FLOAT_BINARY = ("atan2", "copysign", "fmod", "pow")
PREDICATES = ("isnan", "isinf", "isfinite")


@dataclass(frozen=True)
class MathCall:
    c: str
    result: Type
    floats: bool
    ints: tuple[int, ...] = ()


CALLS: dict[tuple[str, int], MathCall] = {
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
ARITIES = {name: tuple(n for key, n in CALLS if key == name) for name, _ in CALLS}
