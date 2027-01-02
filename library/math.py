from collections.abc import Iterable
from typing import NoReturn

__all__ = [
    "acos",
    "acosh",
    "asin",
    "asinh",
    "atan",
    "atan2",
    "atanh",
    "cbrt",
    "ceil",
    "comb",
    "copysign",
    "cos",
    "cosh",
    "degrees",
    "dist",
    "e",
    "erf",
    "erfc",
    "exp",
    "exp2",
    "expm1",
    "fabs",
    "factorial",
    "floor",
    "fmod",
    "frexp",
    "fsum",
    "gamma",
    "gcd",
    "hypot",
    "inf",
    "isclose",
    "isfinite",
    "isinf",
    "isnan",
    "isqrt",
    "lcm",
    "ldexp",
    "lgamma",
    "log",
    "log10",
    "log1p",
    "log2",
    "modf",
    "nan",
    "nextafter",
    "perm",
    "pi",
    "pow",
    "prod",
    "radians",
    "remainder",
    "sin",
    "sinh",
    "sqrt",
    "tan",
    "tanh",
    "tau",
    "trunc",
    "ulp",
]

e = 2.718281828459045
pi = 3.141592653589793
tau = 6.283185307179586
inf = float("inf")
nan = float("nan")

LANCZOS = 6.024680040776729583740234375
LANCZOS_LESS = 5.524680040776729583740234375
LANCZOS_TOP: list[float] = [
    23531376880.410759688572007674451636754734846804940,
    42919803642.649098768957899047001988850926355848959,
    35711959237.355668049440185451547166705960488635843,
    17921034426.037209699919755754458931112671403265390,
    6039542586.3520280050642916443072979210699388420708,
    1439720407.3117216736632230727949123939715485786372,
    248874557.86205415651146038641322942321632125127801,
    31426415.585400194380614231628318205362874684987640,
    2876370.6289353724412254090516208496135991145378768,
    186056.26539522349504029498971604569928220784236328,
    8071.6720023658162106380029022722506138218516325024,
    210.82427775157934587250973392071336271166969580291,
    2.5066282746310002701649081771338373386264310793408,
]
LANCZOS_BOTTOM: list[float] = [
    0.0,
    39916800.0,
    120543840.0,
    150917976.0,
    105258076.0,
    45995730.0,
    13339535.0,
    2637558.0,
    357423.0,
    32670.0,
    1925.0,
    66.0,
    1.0,
]
LARGEST = 9223372036854775807
WHOLE_ROOT = 3037000499


def raw_sqrt(x: float) -> float: ...


def raw_bits(x: float) -> int: ...


def math_acos(x: float) -> float: ...


def math_acosh(x: float) -> float: ...


def math_asin(x: float) -> float: ...


def math_asinh(x: float) -> float: ...


def math_atan(x: float) -> float: ...


def math_atan2(y: float, x: float) -> float: ...


def math_atanh(x: float) -> float: ...


def math_cbrt(x: float) -> float: ...


def math_cos(x: float) -> float: ...


def math_cosh(x: float) -> float: ...


def math_erf(x: float) -> float: ...


def math_erfc(x: float) -> float: ...


def math_exp(x: float) -> float: ...


def math_exp2(x: float) -> float: ...


def math_expm1(x: float) -> float: ...


def math_hypot(x: float, y: float) -> float: ...


def math_ldexp(x: float, power: int) -> float: ...


def math_log(x: float) -> float: ...


def math_log10(x: float) -> float: ...


def math_log1p(x: float) -> float: ...


def math_log2(x: float) -> float: ...


def math_nextafter(x: float, y: float) -> float: ...


def math_remainder(x: float, y: float) -> float: ...


def math_sin(x: float) -> float: ...


def math_sinh(x: float) -> float: ...


def math_tan(x: float) -> float: ...


def math_tanh(x: float) -> float: ...


def outside() -> NoReturn:
    raise ValueError("math domain error")


def too_large() -> NoReturn:
    raise OverflowError("math range error")


def within(x: float, made: float) -> float:
    if made - made != 0.0 and x - x == 0.0:
        outside()
    if made != made and x == x:
        outside()
    return made


def growing(x: float, made: float) -> float:
    if made - made != 0.0 and x - x == 0.0:
        too_large()
    return made


def sqrt(x: int | float) -> float:
    given = float(x)
    if given < 0.0:
        outside()
    return raw_sqrt(given)


def acos(x: int | float) -> float:
    return within(float(x), math_acos(float(x)))


def acosh(x: int | float) -> float:
    return within(float(x), math_acosh(float(x)))


def asin(x: int | float) -> float:
    return within(float(x), math_asin(float(x)))


def asinh(x: int | float) -> float:
    return math_asinh(float(x))


def atan(x: int | float) -> float:
    return math_atan(float(x))


def atan2(y: int | float, x: int | float) -> float:
    return math_atan2(float(y), float(x))


def atanh(x: int | float) -> float:
    return within(float(x), math_atanh(float(x)))


def cbrt(x: int | float) -> float:
    return math_cbrt(float(x))


def cos(x: int | float) -> float:
    return within(float(x), math_cos(float(x)))


def cosh(x: int | float) -> float:
    return growing(float(x), math_cosh(float(x)))


def erf(x: int | float) -> float:
    return math_erf(float(x))


def erfc(x: int | float) -> float:
    return math_erfc(float(x))


def exp(x: int | float) -> float:
    return growing(float(x), math_exp(float(x)))


def exp2(x: int | float) -> float:
    return growing(float(x), math_exp2(float(x)))


def expm1(x: int | float) -> float:
    return growing(float(x), math_expm1(float(x)))


def log10(x: int | float) -> float:
    return within(float(x), math_log10(float(x)))


def log1p(x: int | float) -> float:
    return within(float(x), math_log1p(float(x)))


def log2(x: int | float) -> float:
    return within(float(x), math_log2(float(x)))


def log(x: int | float, base: int | float | None = None) -> float:
    made = within(float(x), math_log(float(x)))
    if base is None:
        return made
    return made / within(float(base), math_log(float(base)))


def sin(x: int | float) -> float:
    return within(float(x), math_sin(float(x)))


def sinh(x: int | float) -> float:
    return growing(float(x), math_sinh(float(x)))


def tan(x: int | float) -> float:
    return within(float(x), math_tan(float(x)))


def tanh(x: int | float) -> float:
    return math_tanh(float(x))


def fabs(x: int | float) -> float:
    return abs(float(x))


def degrees(x: int | float) -> float:
    return float(x) * (180.0 / pi)


def radians(x: int | float) -> float:
    return float(x) * (pi / 180.0)


def copysign(x: int | float, y: int | float) -> float:
    return raw_copysign(float(x), float(y))


def isnan(x: int | float) -> bool:
    return float(x) != float(x)


def isinf(x: int | float) -> bool:
    return abs(float(x)) == inf


def isfinite(x: int | float) -> bool:
    return float(x) - float(x) == 0.0


@asks("__floor__")
def floor(x: int | float) -> int:
    return x if isinstance(x, int) else float_to_int(raw_floor(x))


@asks("__ceil__")
def ceil(x: int | float) -> int:
    return x if isinstance(x, int) else float_to_int(-raw_floor(-x))


@asks("__trunc__")
def trunc(x: int | float) -> int:
    return x if isinstance(x, int) else float_to_int(raw_trunc(x))


def fmod(x: int | float, y: int | float) -> float:
    top, bottom = float(x), float(y)
    if top == top and bottom == bottom and (abs(top) == inf or bottom == 0.0):
        outside()
    return top if abs(bottom) == inf and top == top else raw_remainder(top, bottom)


def remainder(x: int | float, y: int | float) -> float:
    top, bottom = float(x), float(y)
    if top == top and bottom == bottom and (abs(top) == inf or bottom == 0.0):
        outside()
    return math_remainder(top, bottom)


def pow(x: int | float, y: int | float) -> float:
    base, power = float(x), float(y)
    made = raw_pow(base, power)
    if made - made == 0.0 or base - base != 0.0 or power - power != 0.0:
        return made
    if made != made or base == 0.0:
        outside()
    too_large()


def ldexp(x: int | float, i: int) -> float:
    given = float(x)
    if given == 0.0 or given - given != 0.0:
        return given
    return growing(given, math_ldexp(given, max(-3000, min(3000, i))))


def frexp(x: int | float) -> tuple[float, int]:
    left = float(x)
    if left == 0.0 or left - left != 0.0:
        return left, 0
    power = 0
    if abs(left) < 2.2250738585072014e-308:
        left *= 18014398509481984.0
        power = -54
    bits = raw_bits(abs(left)) >> 52
    return math_ldexp(left, 1022 - bits), bits - 1022 + power


def modf(x: int | float) -> tuple[float, float]:
    given = float(x)
    if abs(given) == inf:
        return raw_copysign(0.0, given), given
    whole = raw_trunc(given)
    return raw_copysign(given - whole, given), whole


def nextafter(x: int | float, y: int | float) -> float:
    return math_nextafter(float(x), float(y))


def ulp(x: int | float) -> float:
    given = abs(float(x))
    if given - given != 0.0:
        return given
    above = math_nextafter(given, inf)
    return given - math_nextafter(given, 0.0) if above == inf else above - given


def isclose(a: int | float, b: int | float, *, rel_tol: int | float = 1e-09, abs_tol: int | float = 0.0) -> bool:
    left, right, share, least = float(a), float(b), float(rel_tol), float(abs_tol)
    if share < 0.0 or least < 0.0:
        raise ValueError("tolerances must be non-negative")
    if left == right:
        return True
    if abs(left) == inf or abs(right) == inf:
        return False
    apart = abs(right - left)
    return apart <= abs(share * right) or apart <= abs(share * left) or apart <= least


def length(parts: list[float]) -> float:
    most = 0.0
    is_lost = False
    for part in parts:
        is_lost = is_lost or part != part
        most = max(most, abs(part))
    if most == inf:
        return inf
    if is_lost:
        return nan
    if most == 0.0 or len(parts) == 1:
        return most
    return scaled_length(parts, most) if len(parts) > 2 else math_hypot(parts[0], parts[1])


def scaled_length(parts: list[float], most: float) -> float:
    power = frexp(most)[1]
    total = 1.0
    lost = 0.0
    squares = 0.0
    for part in parts:
        x = math_ldexp(part, -power)
        high, low = exact_product(x, x)
        made = total + high
        lost += high - (made - total)
        total = made
        squares += low
    root = raw_sqrt(total - 1.0 + (lost + squares))
    high, low = exact_product(-root, root)
    made = total + high
    lost += high - (made - total)
    total = made
    squares += low
    left = total - 1.0 + (lost + squares)
    return math_ldexp(root + left / (2.0 * root), power)


def exact_product(x: float, y: float) -> tuple[float, float]:
    made = x * y
    split = x * 134217729.0
    top_x = split - (split - x)
    split = y * 134217729.0
    top_y = split - (split - y)
    low_x, low_y = x - top_x, y - top_y
    return made, low_x * low_y - (((made - top_x * top_y) - low_x * top_y) - top_x * low_y)


def hypot(*coordinates: int | float) -> float:
    return length([float(one) for one in coordinates])


def dist[S: (int, float), T: (int, float)](p: Iterable[S], q: Iterable[T]) -> float:
    start = [float(one) for one in p]
    end = [float(one) for one in q]
    if len(start) != len(end):
        raise ValueError("both points must have the same number of dimensions")
    return length([a - b for a, b in zip(start, end)])


def fsum[T: (int, float)](seq: Iterable[T]) -> float:
    parts: list[float] = []
    special = 0.0
    infinities = 0.0
    for one in seq:
        x = float(one)
        given = x
        count = 0
        for at in range(len(parts)):
            y = parts[at]
            if abs(x) < abs(y):
                x, y = y, x
            high = x + y
            low = y - (high - x)
            if low != 0.0:
                parts[count] = low
                count += 1
            x = high
        del parts[count:]
        if x == 0.0:
            continue
        if x - x == 0.0:
            parts.append(x)
            continue
        if given - given == 0.0:
            raise OverflowError("intermediate overflow in fsum")
        infinities += given if abs(given) == inf else 0.0
        special += given
        parts.clear()
    if special == 0.0:
        return rounded_sum(parts)
    if infinities != infinities:
        raise ValueError("-inf + inf in fsum")
    return special


def rounded_sum(parts: list[float]) -> float:
    at = len(parts) - 1
    if at < 0:
        return 0.0
    high = parts[at]
    low = 0.0
    while at > 0 and low == 0.0:
        at -= 1
        x = high
        high = x + parts[at]
        low = parts[at] - (high - x)
    if at > 0 and ((low < 0.0 and parts[at - 1] < 0.0) or (low > 0.0 and parts[at - 1] > 0.0)):
        twice = low * 2.0
        made = high + twice
        if twice == made - high:
            return made
    return high


def prod__1[T: (int, float)](iterable: Iterable[T]) -> T:
    made: T = 1
    for one in iterable:
        made = made * one
    return made


def prod[T: (int, float)](iterable: Iterable[T], *, start: T) -> T:
    for one in iterable:
        start = start * one
    return start


def common(a: int, b: int) -> int:
    if a == -LARGEST - 1 or b == -LARGEST - 1:
        if a == b or a == 0 or b == 0:
            raise OverflowError("integer result does not fit in 64 bits")
        a, b = (b, a % b) if b != -LARGEST - 1 else (a, b % a)
    a, b = abs(a), abs(b)
    while b != 0:
        a, b = b, a % b
    return a


def gcd(*integers: int) -> int:
    made = 0
    for one in integers:
        made = common(made, one)
    return made


def lcm(*integers: int) -> int:
    made = 1
    for one in integers:
        made = 0 if one == 0 or made == 0 else abs(made // common(made, one) * one)
    return made


def isqrt(n: int) -> int:
    if n < 0:
        raise ValueError("isqrt() argument must be nonnegative")
    root = min(raw_whole(raw_sqrt(float(n))), WHOLE_ROOT)
    while root * root > n:
        root -= 1
    while root < WHOLE_ROOT and (root + 1) * (root + 1) <= n:
        root += 1
    return root


def factorial(x: int) -> int:
    if x < 0:
        raise ValueError("factorial() not defined for negative values")
    made = 1
    for n in range(2, x + 1):
        made *= n
    return made


def perm(n: int, k: int | None = None) -> int:
    if k is None:
        return factorial(n)
    if n < 0:
        raise ValueError("n must be a non-negative integer")
    if k < 0:
        raise ValueError("k must be a non-negative integer")
    if k > n:
        return 0
    made = 1
    for left in range(n, n - k, -1):
        made *= left
    return made


def comb(n: int, k: int) -> int:
    if n < 0:
        raise ValueError("n must be a non-negative integer")
    if k < 0:
        raise ValueError("k must be a non-negative integer")
    if k > n:
        return 0
    made = 1
    for at in range(1, min(k, n - k) + 1):
        top = n - at + 1
        shared = common(made, at)
        made = made // shared * (top // (at // shared))
    return made


def lanczos(x: float) -> float:
    top, bottom = 0.0, 0.0
    if x < 5.0:
        for at in range(len(LANCZOS_TOP) - 1, -1, -1):
            top = top * x + LANCZOS_TOP[at]
            bottom = bottom * x + LANCZOS_BOTTOM[at]
    else:
        for at in range(len(LANCZOS_TOP)):
            top = top / x + LANCZOS_TOP[at]
            bottom = bottom / x + LANCZOS_BOTTOM[at]
    return top / bottom


def sine_of_pi(x: float) -> float:
    y = raw_remainder(abs(x), 2.0)
    turn = round(2.0 * y)
    if turn == 0:
        made = math_sin(pi * y)
    elif turn == 1:
        made = math_cos(pi * (y - 0.5))
    elif turn == 2:
        made = math_sin(pi * (1.0 - y))
    elif turn == 3:
        made = -math_cos(pi * (y - 1.5))
    else:
        made = math_sin(pi * (y - 2.0))
    return raw_copysign(1.0, x) * made


def gamma(x: int | float) -> float:
    given = float(x)
    if given - given != 0.0:
        if given == -inf:
            outside()
        return given
    if given == 0.0:
        outside()
    if given == raw_floor(given):
        if given < 0.0:
            outside()
        if given <= 23.0:
            whole = 1.0
            for n in range(2, raw_whole(given)):
                whole *= float(n)
            return whole
    size = abs(given)
    if size < 1e-20:
        return growing(given, 1.0 / given)
    if size > 200.0:
        if given < 0.0:
            return 0.0 / sine_of_pi(given)
        too_large()
    return growing(given, gamma_of(given, size))


def gamma_of(x: float, size: float) -> float:
    y = size + LANCZOS_LESS
    if size > LANCZOS_LESS:
        lost = y - size - LANCZOS_LESS
    else:
        lost = y - LANCZOS_LESS - size
    lost = lost * LANCZOS / y
    if x < 0.0:
        made = -pi / sine_of_pi(size) / size * math_exp(y) / lanczos(size)
        made -= lost * made
        if size < 140.0:
            return made / raw_pow(y, size - 0.5)
        root = raw_pow(y, size / 2.0 - 0.25)
        return made / root / root
    made = lanczos(size) / math_exp(y)
    made += lost * made
    if size < 140.0:
        return made * raw_pow(y, size - 0.5)
    root = raw_pow(y, size / 2.0 - 0.25)
    return made * root * root


def lgamma(x: int | float) -> float:
    given = float(x)
    if given - given != 0.0:
        return given if given != given else inf
    if given == raw_floor(given) and given <= 2.0:
        if given <= 0.0:
            outside()
        return 0.0
    size = abs(given)
    if size < 1e-20:
        return -math_log(size)
    made = math_log(lanczos(size)) - LANCZOS
    made += (size - 0.5) * (math_log(size + LANCZOS - 0.5) - 1.0)
    if given < 0.0:
        made = 1.1447298858494001741 - math_log(abs(sine_of_pi(size))) - math_log(size) - made
    return growing(given, made)
