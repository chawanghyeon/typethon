from typing import NamedTuple, Self

from _naturals import added, divided, limbs_of, order, root, shifted, taken_from, text_of, times
from _contexts import Entry, changed_context, next_number, on_switch, running_context
from typethon import Raw, inout

__all__ = [
    "MAX_EMAX",
    "MAX_PREC",
    "MIN_EMIN",
    "ROUND_05UP",
    "ROUND_CEILING",
    "ROUND_DOWN",
    "ROUND_FLOOR",
    "ROUND_HALF_DOWN",
    "ROUND_HALF_EVEN",
    "ROUND_HALF_UP",
    "ROUND_UP",
    "Clamped",
    "Context",
    "Decimal",
    "DecimalException",
    "DecimalTuple",
    "DivisionByZero",
    "FloatOperation",
    "Inexact",
    "InvalidOperation",
    "Overflow",
    "Rounded",
    "Subnormal",
    "Underflow",
    "getcontext",
    "localcontext",
    "setcontext",
]
__lacks__ = {
    "BasicContext": "write `Context(prec=9, rounding=ROUND_HALF_UP)`",
    "DefaultContext": "write `Context()`, or change what `getcontext()` gives",
    "ExtendedContext": "its operations give NaN where others raise; write `Context(prec=9)`",
    "HAVE_CONTEXTVAR": "each task has a context of its own",
    "HAVE_THREADS": "each task has a context of its own",
}

ROUND_DOWN = "ROUND_DOWN"
ROUND_HALF_UP = "ROUND_HALF_UP"
ROUND_HALF_EVEN = "ROUND_HALF_EVEN"
ROUND_CEILING = "ROUND_CEILING"
ROUND_FLOOR = "ROUND_FLOOR"
ROUND_UP = "ROUND_UP"
ROUND_HALF_DOWN = "ROUND_HALF_DOWN"
ROUND_05UP = "ROUND_05UP"
MAX_PREC = 999999999999999999
MAX_EMAX = 999999999999999999
MIN_EMIN = -999999999999999999

MODES: list[str] = [
    "ROUND_DOWN",
    "ROUND_HALF_UP",
    "ROUND_HALF_EVEN",
    "ROUND_CEILING",
    "ROUND_FLOOR",
    "ROUND_UP",
    "ROUND_HALF_DOWN",
    "ROUND_05UP",
]
DOWN = 0
HALF_UP = 1
HALF_EVEN = 2
CEILING = 3
FLOOR = 4
UP = 5
HALF_DOWN = 6

EMAX = 999999
WIDE = 900000
WHOLE = 1000000000000000000
LEAST_TENS = -1999999999999999997
INFINITE = 2
QUIET = 4
LOUD = 8
NEVER_A_NUMBER = QUIET | LOUD
POWERS: list[int] = [
    1,
    10,
    100,
    1000,
    10000,
    100000,
    1000000,
    10000000,
    100000000,
    1000000000,
    10000000000,
    100000000000,
    1000000000000,
    10000000000000,
    100000000000000,
    1000000000000000,
    10000000000000000,
    100000000000000000,
    1000000000000000000,
]


class DecimalException(ArithmeticError): ...


class Clamped(DecimalException): ...


class InvalidOperation(DecimalException): ...


class DivisionByZero(DecimalException, ZeroDivisionError): ...


class Inexact(DecimalException): ...


class Rounded(DecimalException): ...


class Subnormal(DecimalException): ...


class Overflow(Inexact, Rounded): ...


class Underflow(Inexact, Rounded, Subnormal): ...


class FloatOperation(DecimalException, TypeError): ...


def kind_named(name: str) -> str:
    return f"[<class 'decimal.{name}'>]"


def invalid(name: str = "InvalidOperation") -> InvalidOperation:
    return InvalidOperation(kind_named(name))


class DecimalTuple(NamedTuple):
    sign: int
    digits: tuple[int, ...]
    exponent: int


class Parts(NamedTuple):
    form: int
    small: int
    tens: int
    big: str


class Setting:
    def __init__(self, prec: int, mode: int) -> None:
        self.prec: int = prec
        self.mode: int = mode
        self.most: int = POWERS[min(prec, 18)]


def mode_of(name: str) -> int:
    if name == "ROUND_HALF_UP":
        return HALF_UP
    if name == "ROUND_HALF_EVEN":
        return HALF_EVEN
    for mode, known in enumerate(MODES):
        if known == name:
            return mode
    raise TypeError(
        "valid values for rounding are:\n  [ROUND_CEILING, ROUND_FLOOR, ROUND_UP, ROUND_DOWN,\n"
        "   ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN,\n   ROUND_05UP]"
    )


def must_be_precise(prec: int) -> None:
    if prec < 1 or prec > MAX_PREC:
        raise ValueError("valid range for prec is [1, MAX_PREC]")


@handle
class Context:
    def __init__(self, prec: int = 28, rounding: str = ROUND_HALF_EVEN) -> None:
        must_be_precise(prec)
        self.held: Cell[Setting] = cell(Setting(prec, mode_of(rounding)))

    @property
    def prec(self) -> int:
        return raw_at(self.held.spot, 0).prec

    @prec.setter
    def prec(self, value: int) -> None:
        must_be_precise(value)
        raw_drop(self.held.spot, 0)
        raw_put(self.held.spot, 0, Setting(value, mode_of(self.rounding)))

    @property
    def rounding(self) -> str:
        return MODES[raw_at(self.held.spot, 0).mode]

    @rounding.setter
    def rounding(self, value: str) -> None:
        made = Setting(self.prec, mode_of(value))
        raw_drop(self.held.spot, 0)
        raw_put(self.held.spot, 0, made)

    def copy(self) -> "Context":
        return Context(self.prec, self.rounding)

    def create_decimal(self, num: "Decimal | int | str | float" = "0") -> "Decimal":
        if isinstance(num, str) and (num != num.strip() or "_" in num):
            raise invalid("ConversionSyntax")
        setting = raw_at(self.held.spot, 0)
        value = coerced(num)
        if value.form & NEVER_A_NUMBER != 0 and value.size() > setting.prec:
            raise invalid("ConversionSyntax")
        return fixed_by(value, setting.prec, setting.mode)

    def create_decimal_from_float(self, f: float) -> "Decimal":
        return self.create_decimal(f)

    def abs(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return abs(coerced(a))

    def add(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) + b

    def compare(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).compare(b)

    def divide(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) / b

    def divide_int(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) // b

    def divmod(self, a: "Decimal | int", b: "Decimal | int") -> tuple["Decimal", "Decimal"]:
        with localcontext(self):
            return divmod(coerced(a), b)

    def fma(self, a: "Decimal | int", b: "Decimal | int", c: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).fma(b, c)

    def max(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).max(b)

    def min(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).min(b)

    def minus(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return -coerced(a)

    def multiply(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) * b

    def normalize(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).normalize()

    def plus(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return +coerced(a)

    def power(self, a: "Decimal | int", b: int) -> "Decimal":
        with localcontext(self):
            return coerced(a) ** b

    def quantize(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).quantize(b)

    def remainder(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) % b

    def remainder_near(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).remainder_near(b)

    def scaleb(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).scaleb(b)

    def sqrt(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).sqrt()

    def subtract(self, a: "Decimal | int", b: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a) - b

    def to_integral_value(self, a: "Decimal | int") -> "Decimal":
        with localcontext(self):
            return coerced(a).to_integral_value()


current: Context = Context()


BASE: Context = current
IS_TOLD: Cell[bool] = cell(False)
OWN: int = next_number()


class Kept(Entry):
    def __init__(self, context: Context) -> None:
        self.context: Context = context


def own_context() -> Context | None:
    state = running_context()
    if state is None:
        return None
    entry = state.at().values.get(OWN)
    if entry is None:
        return None
    held = entry.at()
    return held.context if isinstance(held, Kept) else None


def turned() -> None:
    global current
    current = own_context() or BASE


def getcontext() -> Context:
    found = own_context()
    if found is not None:
        return found
    made = Context()
    setcontext(made)
    return made


def setcontext(context: Context) -> None:
    global current
    if not IS_TOLD.at():
        raw_put(IS_TOLD.spot, 0, True)
        on_switch(turned)
    made: Entry = Kept(context)
    changed_context().at().values[OWN] = cell(made)
    current = context


@handle
class localcontext:  # noqa: N801
    def __init__(self, ctx: Context | None = None, *, prec: int | None = None, rounding: str | None = None) -> None:
        made = getcontext() if ctx is None else ctx
        self.made: Context = Context(made.prec if prec is None else prec, made.rounding if rounding is None else rounding)
        self.before: Context = self.made

    def __enter__(self: inout[Self]) -> Context:
        self.before = getcontext()
        setcontext(self.made)
        return self.made

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: object) -> None:
        setcontext(self.before)


def size_of(value: int) -> int:
    size = 1 if value < 1000000000 else 10
    while value >= POWERS[size]:
        size += 1
    return size


def made(form: int, small: int, tens: int) -> "Decimal":
    made = ZERO
    made.form, made.small, made.tens = form, small, tens
    return made


def parts_of(form: int, digits: str, tens: int) -> Parts:
    start = 0
    stop = raw_text_bytes(digits)
    while start < stop and raw_text_byte(digits, start) == 48:
        start += 1
    if stop - start > 18:
        return Parts(form, -1, tens, digits[start:])
    small = 0
    for at in range(start, stop):
        small = small * 10 + raw_text_byte(digits, at) - 48
    return Parts(form, small, tens, "")


def made_of(form: int, digits: str, tens: int) -> "Decimal":
    parts = parts_of(form, digits, tens)
    whole = made(form, parts.small, tens)
    whole.big = parts.big
    return whole


def is_raised(digits: str, keep: int, is_negative: bool, mode: int) -> bool:
    first = raw_text_byte(digits, keep) - 48
    rest = False
    for at in range(keep + 1, raw_text_bytes(digits)):
        if raw_text_byte(digits, at) != 48:
            rest = True
            break
    last = raw_text_byte(digits, keep - 1) - 48 if keep > 0 else 0
    return is_up(mode, is_negative, last, 1 if first > 5 else -1 if first < 5 else 1 if rest else 0, first > 0 or rest)


def is_up(mode: int, is_negative: bool, last: int, half: int, is_inexact: bool) -> bool:
    if not is_inexact or mode == DOWN:
        return False
    if mode == HALF_EVEN:
        return half > 0 or half == 0 and last % 2 == 1
    if mode == HALF_UP:
        return half >= 0
    if mode == HALF_DOWN:
        return half > 0
    if mode == CEILING:
        return not is_negative
    if mode == FLOOR:
        return is_negative
    return mode == UP or last == 0 or last == 5


def next_digits(digits: str) -> str:
    return text_of(added(limbs_of(digits), [1]))


def fixed(form: int, small: int, tens: int) -> "Decimal":
    setting = raw_at(current.held.spot, 0)
    if small < setting.most and -WIDE <= tens <= WIDE:
        return made(form, small, tens)
    return fixed_text(form, str(small), tens, setting.prec, setting.mode)


def fixed_now(form: int, digits: str, tens: int) -> "Decimal":
    setting = raw_at(current.held.spot, 0)
    return fixed_text(form, digits, tens, setting.prec, setting.mode)


def rounded_now(value: "Decimal") -> "Decimal":
    if value.form & NEVER_A_NUMBER != 0:
        return not_a_number(value, value)
    setting = raw_at(current.held.spot, 0)
    return fixed_by(value, setting.prec, setting.mode)


def fixed_by(value: "Decimal", prec: int, mode: int) -> "Decimal":
    return value if value.form > 1 else fixed_text(value.form, value.digits(), value.tens, prec, mode)


def fixed_text(form: int, digits: str, tens: int, prec: int, mode: int) -> "Decimal":
    lowest = 1 - EMAX - prec + 1 - 1
    highest = EMAX - prec + 1
    if digits == "0":
        return made(form, 0, min(max(tens, lowest), EMAX))
    size = raw_text_bytes(digits)
    least = size + tens - prec
    if least > highest:
        raise Overflow(kind_named("Overflow"))
    least = max(least, lowest)
    if tens >= least:
        return made_of(form, digits, tens)
    keep = size + tens - least
    if keep < 0:
        digits = "1"
        keep = 0
    kept = digits[:keep] if keep > 0 else "0"
    if is_raised(digits if keep > 0 or size + tens == least else "01", max(keep, 0), form & 1 == 1, mode):
        kept = next_digits(kept)
        if raw_text_bytes(kept) > prec:
            kept = kept[:-1]
            least += 1
            if least > highest:
                raise Overflow(kind_named("Overflow"))
    return made_of(form, kept, least)


def scaled(value: "Decimal", tens: int, mode: int) -> "Decimal":
    form = value.form
    if value.small == 0:
        return made(form, 0, tens)
    drop = tens - value.tens
    if drop == 0:
        return value
    if value.small > 0:
        if drop > 18:
            up = is_up(mode, form & 1 == 1, 0, -1, True)
            return made(form, 1 if up else 0, tens)
        if drop > 0:
            unit = POWERS[drop]
            kept = value.small // unit
            rest = value.small - kept * unit
            half = 2 * rest - unit
            if is_up(mode, form & 1 == 1, kept % 10, half, rest > 0):
                kept += 1
            return made(form, kept, tens) if kept < WHOLE else made_of(form, str(kept), tens)
        if drop >= -18 and value.small < POWERS[18 + drop]:
            return made(form, value.small * POWERS[-drop], tens)
    digits = value.digits()
    if drop < 0:
        return made_of(form, digits + "0" * -drop, tens)
    keep = raw_text_bytes(digits) - drop
    if keep < 0:
        digits = "01"
        keep = 0
    kept_text = digits[:keep] if keep > 0 else "0"
    if is_raised(digits, keep, form & 1 == 1, mode):
        kept_text = next_digits(kept_text)
    return made_of(form, kept_text, tens)


def rounded_to(value: "Decimal", places: int, mode: int) -> "Decimal":
    if value.small == 0:
        return value
    made = scaled(value, value.adjusted() + 1 - places, mode)
    if made.adjusted() != value.adjusted():
        made = scaled(made, made.adjusted() + 1 - places, mode)
    return made


def coerced(value: "Decimal | int | str | float") -> "Decimal":
    if isinstance(value, Decimal):
        return value
    return Decimal(value)


def of_int(value: int) -> Parts:
    form = 1 if value < 0 else 0
    if -WHOLE < value < WHOLE:
        return Parts(form, abs(value), 0, "")
    return parts_of(form, str(value)[form:], 0)


def of_float(value: float) -> Parts:
    form = 1 if str(value).startswith("-") else 0
    if value != value:
        return Parts(QUIET, 0, 0, "")
    if value in (float("inf"), float("-inf")):
        return Parts(form | INFINITE, 0, 0, "")
    value = abs(value)
    ups = 0
    while value >= 9007199254740992.0:
        value /= 2.0
        ups += 1
    downs = 0
    while value != float(int(value)):
        value *= 2.0
        downs += 1
    limbs = limbs_of(str(int(value)))
    for _ in range(ups // 29):
        limbs = times(limbs, [536870912])
    limbs = times(limbs, [1 << ups % 29])
    for _ in range(downs // 12):
        limbs = times(limbs, [244140625])
    for _ in range(downs % 12):
        limbs = times(limbs, [5])
    return parts_of(form, text_of(limbs), -downs)


def of_parts(sign: int, digits: tuple[int, ...], exponent: int) -> Parts:
    if sign not in (0, 1):
        raise ValueError("sign must be an integer with the value 0 or 1")
    for digit in digits:
        if not 0 <= digit <= 9:
            raise ValueError("coefficient must be a tuple of digits")
    return parts_of(sign, "".join([str(digit) for digit in digits]), exponent)


def plain_digits(text: str) -> str | None:
    made: list[str] = []
    for letter in text:
        if not letter.isdecimal():
            return None
        made.append(str(int(letter)))
    return "".join(made)


def of_text(text: str) -> Parts:
    size = raw_text_bytes(text)
    first = raw_text_byte(text, 0) if size > 0 else 0
    at = 1 if first == 45 or first == 43 else 0
    if size - at > 18 or size == at:
        return of_any_text(text)
    small = 0
    dot = -1
    for spot in range(at, size):
        byte = raw_text_byte(text, spot)
        if byte >= 48 and byte <= 57:
            small = small * 10 + byte - 48
        elif byte == 46 and dot < 0:
            dot = spot
        else:
            return of_any_text(text)
    if dot >= 0 and size - at == 1:
        return of_any_text(text)
    return Parts(1 if first == 45 else 0, small, 0 if dot < 0 else dot + 1 - size, "")


def of_any_text(text: str) -> Parts:
    text = text.strip().replace("_", "")
    form = 1 if text.startswith("-") else 0
    if text.startswith(("-", "+")):
        text = text[1:]
    low = text.lower()
    if low in ("inf", "infinity"):
        return Parts(form | INFINITE, 0, 0, "")
    for start, kind in (("nan", QUIET), ("snan", LOUD)):
        if low.startswith(start):
            payload = plain_digits(low[len(start) :])
            if payload is None:
                raise invalid("ConversionSyntax")
            return parts_of(form | kind, payload, 0)
    number, mark, power = low.partition("e")
    whole, dot, part = number.partition(".")
    digits = plain_digits(whole + part)
    sign = power[:1] if power[:1] in ("-", "+") else ""
    tens = plain_digits(power[len(sign) :])
    if digits is None or digits == "" or tens is None or (mark != "" and tens == ""):
        raise invalid("ConversionSyntax")
    tens = tens.lstrip("0")
    exponent = int(tens or "0") if len(tens) < 19 or len(tens) == 19 and tens < "4" else 4 * WHOLE
    parts = parts_of(form, digits, (-exponent if sign == "-" else exponent) - len(part))
    size = len(parts.big) if parts.small < 0 else size_of(parts.small)
    if parts.tens < LEAST_TENS or parts.tens + size - 1 > MAX_EMAX:
        raise invalid()
    return parts


def not_a_number(a: "Decimal", b: "Decimal") -> "Decimal":
    if (a.form | b.form) & LOUD != 0:
        raise invalid()
    nan = a if a.form & QUIET != 0 else b
    prec = raw_at(current.held.spot, 0).prec
    return nan if nan.size() <= prec else made_of(nan.form, nan.digits()[-prec:], 0)


def aligned(a: "Decimal", b: "Decimal", prec: int) -> tuple[list[int], list[int], int]:
    upper, lower = (a, b) if a.tens >= b.tens else (b, a)
    high = limbs_of(upper.digits())
    low = limbs_of(lower.digits())
    tens = lower.tens
    least = upper.tens + min(-1, upper.size() - prec - 2)
    if lower.size() + tens - 1 < least:
        low = [1]
        tens = least
    high = shifted(high, upper.tens - tens)
    return (high, low, tens) if a.tens >= b.tens else (low, high, tens)


def summed(a: "Decimal", b: "Decimal", flip: int) -> "Decimal":
    a_sign = a.form & 1
    b_sign = b.form & 1 ^ flip
    if (a.form | b.form) > 1:
        return sum_of_specials(a, b, b_sign)
    gap = a.tens - b.tens
    if gap == 0 and a.small >= 0 and b.small >= 0:
        return sum_of_small((a_sign, a.small), (b_sign, b.small), a.tens)
    if gap > 0 and gap < 19 and a.small >= 0 and a.small < POWERS[18 - gap] and b.small >= 0:
        return sum_of_small((a_sign, a.small * POWERS[gap]), (b_sign, b.small), b.tens)
    if gap < 0 and gap > -19 and b.small >= 0 and b.small < POWERS[18 + gap] and a.small >= 0:
        return sum_of_small((a_sign, a.small), (b_sign, b.small * POWERS[-gap]), a.tens)
    setting = raw_at(current.held.spot, 0)
    tens = min(a.tens, b.tens)
    zero_sign = a_sign if a_sign == b_sign else 1 if setting.mode == FLOOR else 0
    if a.small == 0 and b.small == 0:
        return fixed(zero_sign, 0, tens)
    if a.small == 0 or b.small == 0:
        other, sign = (b, b_sign) if a.small == 0 else (a, a_sign)
        whole = scaled(other, max(tens, other.tens - setting.prec - 1), setting.mode)
        return fixed_now(sign, whole.digits(), whole.tens)
    left, right, tens = aligned(a, b, setting.prec)
    if a_sign == b_sign:
        return fixed_now(a_sign, text_of(added(left, right)), tens)
    which = order(left, right)
    if which == 0:
        return fixed(zero_sign, 0, tens)
    if which > 0:
        return fixed_now(a_sign, text_of(taken_from(left, right)), tens)
    return fixed_now(b_sign, text_of(taken_from(right, left)), tens)


def sum_of_small(a: tuple[int, int], b: tuple[int, int], tens: int) -> "Decimal":
    if a[0] == b[0]:
        return fixed(a[0], a[1] + b[1], tens)
    rest = a[1] - b[1]
    if rest == 0:
        return fixed(1 if raw_at(current.held.spot, 0).mode == FLOOR else 0, 0, tens)
    return fixed(a[0], rest, tens) if rest > 0 else fixed(b[0], -rest, tens)


def sum_of_specials(a: "Decimal", b: "Decimal", b_sign: int) -> "Decimal":
    if (a.form | b.form) & NEVER_A_NUMBER != 0:
        return not_a_number(a, b)
    if a.form > 1:
        if b.form > 1 and a.form & 1 != b_sign:
            raise invalid()
        return a
    return made(INFINITE | b_sign, 0, 0)


def product(a: "Decimal", b: "Decimal") -> "Decimal":
    sign = (a.form ^ b.form) & 1
    tens = a.tens + b.tens
    if (a.form | b.form) > 1:
        if (a.form | b.form) & NEVER_A_NUMBER != 0:
            return not_a_number(a, b)
        if a.form < 2 and a.small == 0 or b.form < 2 and b.small == 0:
            raise invalid()
        return made(sign | INFINITE, 0, 0)
    if a.small >= 0 and b.small >= 0:
        if a.small < 1000000000 and b.small < 1000000000 or size_of(a.small) + size_of(b.small) < 19:
            return fixed(sign, a.small * b.small, tens)
    return fixed_now(sign, text_of(times(limbs_of(a.digits()), limbs_of(b.digits()))), tens)


def stripped(sign: int, whole: int, tens: int, ideal: int) -> "Decimal":
    while tens < ideal and whole % 10 == 0:
        whole //= 10
        tens += 1
    return fixed(sign, whole, tens)


def quotient_of(a: "Decimal", b: "Decimal", shift: int) -> tuple[str, bool]:
    if shift >= 0 and a.small > 0 and b.small > 0 and b.small < POWERS[14]:
        return quotient_of_small(a.small, b.small, shift)
    left = limbs_of(a.digits())
    right = limbs_of(b.digits())
    quotient, rest = divided(shifted(left, shift), right) if shift >= 0 else divided(left, shifted(right, -shift))
    return text_of(quotient), not rest


def quotient_of_small(a: int, b: int, shift: int) -> tuple[str, bool]:
    maker = TextMaker()
    maker.reserve(shift + 19)
    part = a // b
    rest = a - part * b
    is_started = part > 0
    if is_started:
        maker.add_int(part)
    step = 18 - size_of(b)
    while shift > 0:
        count = min(step, shift)
        shift -= count
        rest *= POWERS[count]
        part = rest // b
        rest -= part * b
        if is_started:
            while count > 0:
                count -= 1
                maker.add_byte(48 + part // POWERS[count] % 10)
        elif part > 0:
            maker.add_int(part)
            is_started = True
    return maker.done(), rest == 0


def ratio(a: "Decimal", b: "Decimal") -> "Decimal":
    sign = (a.form ^ b.form) & 1
    setting = raw_at(current.held.spot, 0)
    if (a.form | b.form) > 1:
        if (a.form | b.form) & NEVER_A_NUMBER != 0:
            return not_a_number(a, b)
        if a.form > 1 and b.form > 1:
            raise invalid()
        return made(sign | INFINITE, 0, 0) if a.form > 1 else made(sign, 0, 1 - EMAX - setting.prec)
    if b.small == 0:
        if a.small == 0:
            raise invalid("DivisionUndefined")
        raise DivisionByZero(kind_named("DivisionByZero"))
    ideal = a.tens - b.tens
    if a.small == 0:
        return fixed(sign, 0, ideal)
    if a.small > 0 and b.small > 0:
        if a.small % b.small == 0:
            return fixed(sign, a.small // b.small, ideal)
        grown = 18 - size_of(a.small)
        whole = a.small * POWERS[grown]
        if whole % b.small == 0:
            return stripped(sign, whole // b.small, ideal - grown, ideal)
    shift = b.size() - a.size() + setting.prec + 1
    digits, is_exact = quotient_of(a, b, shift)
    tens = ideal - shift
    if not is_exact:
        if digits.endswith(("0", "5")):
            digits = next_digits(digits)
        return fixed_now(sign, digits, tens)
    kept = digits.rstrip("0") if tens < ideal else digits
    zeros = min(len(digits) - len(kept), ideal - tens) if tens < ideal else 0
    return fixed_now(sign, digits[: len(digits) - zeros], tens + zeros)


def whole_ratio(a: "Decimal", b: "Decimal") -> tuple["Decimal", "Decimal"]:
    whole, rest = exact_ratio(a, b)
    setting = raw_at(current.held.spot, 0)
    return whole, fixed_by(rest, setting.prec, setting.mode)


def exact_ratio(a: "Decimal", b: "Decimal") -> tuple["Decimal", "Decimal"]:
    sign = (a.form ^ b.form) & 1
    setting = raw_at(current.held.spot, 0)
    ideal = a.tens if b.form > 1 else min(a.tens, b.tens)
    gap = a.adjusted() - b.adjusted()
    if a.small == 0 or b.form > 1 or gap <= -2:
        rest = scaled(a, ideal, setting.mode)
        return made(sign, 0, 0), rest
    if gap > setting.prec:
        raise invalid("DivisionImpossible")
    shift = a.tens - b.tens
    if a.small > 0 and b.small > 0 and -19 < shift < 19:
        left, right = a.small, b.small
        fits = left < POWERS[18 - shift] if shift >= 0 else right < POWERS[18 + shift]
        if fits:
            if shift >= 0:
                left *= POWERS[shift]
            else:
                right *= POWERS[-shift]
            if left // right >= setting.most:
                raise invalid("DivisionImpossible")
            return made(sign, left // right, 0), made(a.form & 1, left % right, ideal)
    upper = shifted(limbs_of(a.digits()), shift)
    lower = shifted(limbs_of(b.digits()), -shift)
    quotient, over = divided(upper, lower)
    digits = text_of(quotient)
    if len(digits) > setting.prec:
        raise invalid("DivisionImpossible")
    return made_of(sign, digits, 0), made_of(a.form & 1, text_of(over), ideal)


def must_divide(a: "Decimal", b: "Decimal", is_rest: bool) -> "Decimal | None":
    if (a.form | b.form) & NEVER_A_NUMBER != 0:
        return not_a_number(a, b)
    if a.form > 1:
        if is_rest or b.form > 1:
            raise invalid()
        return made((a.form ^ b.form) & 1 | INFINITE, 0, 0)
    if b.form < 2 and b.small == 0:
        if is_rest and a.small != 0:
            raise invalid()
        if a.small == 0:
            raise invalid("DivisionUndefined")
        raise DivisionByZero(kind_named("DivisionByZero"))
    return None


def compared(a: "Decimal", b: "Decimal") -> int:
    a_sign = -1 if a.form & 1 == 1 else 1
    b_sign = -1 if b.form & 1 == 1 else 1
    if (a.form | b.form) > 1:
        left = a_sign if a.form > 1 else 0
        right = b_sign if b.form > 1 else 0
        return left - right
    if a.small == 0 or b.small == 0:
        return a_sign if b.small == 0 and a.small != 0 else 0 if b.small == 0 else -b_sign
    if a_sign != b_sign:
        return a_sign
    if a.tens == b.tens and a.small > 0 and b.small > 0:
        return a_sign * (1 if a.small > b.small else -1 if a.small < b.small else 0)
    gap = a.adjusted() - b.adjusted()
    if gap != 0:
        return a_sign if gap > 0 else -a_sign
    left_text = a.digits() + "0" * (a.tens - b.tens)
    right_text = b.digits() + "0" * (b.tens - a.tens)
    return a_sign * (1 if left_text > right_text else -1 if left_text < right_text else 0)


def ordered(a: "Decimal", other: "Decimal | int | float") -> int:
    b = coerced(other)
    if (a.form | b.form) & NEVER_A_NUMBER != 0:
        raise invalid()
    return compared(a, b)


def powered(base: "Decimal", by: int) -> "Decimal":
    setting = raw_at(current.held.spot, 0)
    if by == 0:
        if base.form < 2 and base.small == 0:
            raise invalid()
        return not_a_number(base, base) if base.form & NEVER_A_NUMBER != 0 else made(0, 1, 0)
    if base.form & NEVER_A_NUMBER != 0:
        return not_a_number(base, base)
    sign = base.form & by & 1
    if base.form > 1 or base.small == 0:
        is_large = (base.form > 1) == (by > 0)
        return made(sign | INFINITE, 0, 0) if is_large else made(sign, 0, 0)
    prec = setting.prec + 2 + size_of(abs(by)) + (1 if by < 0 else 0)
    with localcontext(prec=prec, rounding=ROUND_HALF_EVEN):
        start = made(0, 1, 0) / base if by < 0 else base
        whole = start
        left = abs(by)
        bit = 1 << (left.bit_length() - 1)
        while bit > 1:
            bit >>= 1
            whole = whole * whole
            if left & bit != 0:
                whole = whole * start
    return fixed_by(whole, setting.prec, setting.mode)


HASH = 2305843009213693951
TENTH = 2075258708292324556


def times_mod(a: int, b: int) -> int:
    made = 0
    while b > 0:
        if b & 1 == 1:
            made = (made + a) % HASH
        a = (a + a) % HASH
        b >>= 1
    return made


def hash_of(value: "Decimal") -> int:
    digits = value.digits().rstrip("0")
    tens = value.tens + value.size() - len(digits)
    made = 0
    for at in range(raw_text_bytes(digits)):
        twice = (made + made) % HASH
        made = ((twice + twice) % HASH + made) % HASH
        made = ((made + made) % HASH + raw_text_byte(digits, at) - 48) % HASH
    factor = 10 if tens > 0 else TENTH
    left = abs(tens)
    while left > 0:
        if left & 1 == 1:
            made = times_mod(made, factor)
        factor = times_mod(factor, factor)
        left >>= 1
    made = -made if value.form & 1 == 1 else made
    return -2 if made == -1 else made


class Spec:
    def __init__(self, text: str) -> None:
        self.fill: str = " "
        self.align: str = ">"
        self.sign: str = "-"
        self.width: int = 0
        self.has_commas: bool = False
        self.places: int = -1
        self.kind: str = "g"
        self.is_plain: bool = False
        self.is_zeroed: bool = False
        letters = list(text)
        at = 0
        if len(letters) > 1 and letters[1] in "<>=^":
            self.fill = letters[0]
            self.align = letters[1]
            at = 2
        elif letters and letters[0] in "<>=^":
            self.align = letters[0]
            at = 1
        has_align = at > 0
        if at < len(letters) and letters[at] in "+- ":
            self.sign = letters[at]
            at += 1
        if at < len(letters) and letters[at] == "z":
            self.is_plain = True
            at += 1
        if at < len(letters) and letters[at] == "0":
            if has_align:
                raise ValueError("invalid format string")
            self.fill = "0"
            self.align = "="
            self.is_zeroed = True
            at += 1
        start = at
        while at < len(letters) and "0" <= letters[at] <= "9":
            at += 1
        self.width = int("".join(letters[start:at]) or "0")
        if at < len(letters) and letters[at] == ",":
            self.has_commas = True
            at += 1
        if at < len(letters) and letters[at] == ".":
            start = at + 1
            at = start
            while at < len(letters) and "0" <= letters[at] <= "9":
                at += 1
            if at == start:
                raise ValueError("invalid format string")
            self.places = int("".join(letters[start:at]))
        if at < len(letters) and letters[at] in "eEfFgG%n":
            self.kind = letters[at]
            at += 1
        elif self.kind == "g":
            self.kind = ""
        if at < len(letters):
            raise ValueError("invalid format string")

    def finished(self, sign: str, body: str) -> str:
        room = self.width - len(sign) - len(body)
        if room <= 0:
            return sign + body
        if self.align == "<":
            return sign + body + self.fill * room
        if self.align == "=":
            return sign + self.fill * room + body
        if self.align == "^":
            return self.fill * (room // 2) + sign + body + self.fill * (room - room // 2)
        return self.fill * room + sign + body

    def grouped(self, whole: str, room: int) -> str:
        if not self.has_commas:
            return whole
        if self.is_zeroed or self.fill == "0" and self.align == "=":
            while len(whole) + (len(whole) - 1) // 3 < room:
                whole = "0" + whole
        parts: list[str] = []
        stop = len(whole)
        while stop > 0:
            parts.append(whole[max(stop - 3, 0) : stop])
            stop -= 3
        parts.reverse()
        return ",".join(parts)


def formatted(value: "Decimal", text: str) -> str:
    spec = Spec(text)
    mode = raw_at(current.held.spot, 0).mode
    is_percent = spec.kind == "%"
    sign = "-" if value.form & 1 == 1 else "" if spec.sign == "-" else spec.sign
    if value.form > 1:
        body = value.copy_abs().shown(False) + ("%" if is_percent else "")
        if spec.is_zeroed:
            spec.fill = " "
            spec.align = ">"
        return spec.finished(sign, body)
    kind = spec.kind.lower()
    if kind in ("", "n"):
        kind = "g"
    if is_percent:
        value = made_of(value.form, value.digits(), value.tens + 2)
        kind = "f"
    if spec.places >= 0:
        if kind == "e":
            value = rounded_to(value, spec.places + 1, mode)
        elif kind == "f":
            value = scaled(value, -spec.places, mode)
        elif value.size() > max(spec.places, 1):
            value = rounded_to(value, max(spec.places, 1), mode)
    if value.small == 0 and value.tens > 0 and kind == "f":
        value = scaled(value, 0, mode)
    if value.small == 0 and spec.is_plain and value.form & 1 == 1:
        sign = "" if spec.sign == "-" else spec.sign
    digits = value.digits()
    left = value.tens + len(digits)
    dot = left
    if kind == "e":
        dot = 1 - spec.places if value.small == 0 and spec.places >= 0 else 1
    elif kind == "g" and not (value.tens <= 0 and left > -6):
        dot = 1
    if dot < 0:
        whole, part = "0", "0" * -dot + digits
    elif dot > len(digits):
        whole, part = digits + "0" * (dot - len(digits)), ""
    else:
        whole, part = digits[:dot] or "0", digits[dot:]
    tail = "." + part if part != "" else ""
    if left != dot or kind == "e":
        tail += f"{'e' if spec.kind in ('e', 'g', 'n') else 'E'}{left - dot:+d}"
    if is_percent:
        tail += "%"
    whole = spec.grouped(whole, spec.width - len(sign) - len(tail))
    return spec.finished(sign, whole + tail)


@handle
class Decimal:
    def __init__(self, value: "Decimal | int | str | float | tuple[int, tuple[int, ...], int]" = 0) -> None:
        self.form: int = 0
        self.small: int = 0
        self.tens: int = 0
        self.big: str = ""
        if isinstance(value, int):
            parts = of_int(value)
        elif isinstance(value, str):
            parts = of_text(value)
        elif isinstance(value, float):
            parts = of_float(value)
        elif isinstance(value, Decimal):
            parts = Parts(value.form, value.small, value.tens, value.big)
        else:
            parts = of_parts(value[0], value[1], value[2])
        self.form, self.small, self.tens, self.big = parts.form, parts.small, parts.tens, parts.big

    @staticmethod
    def from_float(f: float | int) -> "Decimal":
        return Decimal(f)

    @inner
    def digits(self) -> str:
        return self.big if self.small < 0 else str(self.small)

    @inner
    def size(self) -> int:
        return raw_text_bytes(self.big) if self.small < 0 else size_of(self.small)

    @inner
    def shown(self, is_engineering: bool) -> str:
        sign = "-" if self.form & 1 == 1 else ""
        if self.form > 1:
            payload = "" if self.small == 0 else self.digits()
            return sign + ("Infinity" if self.form < QUIET else "NaN" + payload if self.form < LOUD else "sNaN" + payload)
        digits = self.digits()
        size = raw_text_bytes(digits)
        left = self.tens + size
        dot = left
        if self.tens > 0 or left <= -6:
            dot = 1
            if is_engineering:
                dot = (left + 1) % 3 - 1 if self.small == 0 else (left - 1) % 3 + 1
        if dot <= 0:
            text = sign + "0." + "0" * -dot + digits
        elif dot >= size:
            text = sign + digits + "0" * (dot - size)
        else:
            text = sign + digits[:dot] + "." + digits[dot:]
        return text if left == dot else text + f"E{left - dot:+d}"

    def __str__(self) -> str:
        return self.shown(False)

    def __repr__(self) -> str:
        return f"Decimal('{self.shown(False)}')"

    def __format__(self, spec: str) -> str:
        return self.shown(False) if spec == "" else formatted(self, spec)

    def to_eng_string(self) -> str:
        return self.shown(True)

    def __bool__(self) -> bool:
        return self.form > 1 or self.small != 0

    def __hash__(self) -> int:
        if self.form & LOUD != 0:
            raise TypeError("Cannot hash a signaling NaN value")
        if self.form & QUIET != 0:
            raise TypeError("typethon cannot hash a NaN: CPython hashes it by its address")
        if self.form > 1:
            return -314159 if self.form & 1 == 1 else 314159
        return hash_of(self)

    def __eq__(self, other: "Decimal | int | float") -> bool:
        to = coerced(other)
        if (self.form | to.form) & NEVER_A_NUMBER != 0:
            not_a_number(self, to)
            return False
        return compared(self, to) == 0

    def __lt__(self, other: "Decimal | int | float") -> bool:
        return ordered(self, other) < 0

    def __le__(self, other: "Decimal | int | float") -> bool:
        return ordered(self, other) <= 0

    def __gt__(self, other: "Decimal | int | float") -> bool:
        return ordered(self, other) > 0

    def __ge__(self, other: "Decimal | int | float") -> bool:
        return ordered(self, other) >= 0

    def compare(self, other: "Decimal | int") -> "Decimal":
        to = coerced(other)
        if (self.form | to.form) & NEVER_A_NUMBER != 0:
            return not_a_number(self, to)
        which = compared(self, to)
        return Decimal(1 if which > 0 else -1 if which < 0 else 0)

    def __neg__(self) -> "Decimal":
        if self.form > 1:
            return self.copy_negate() if self.form < QUIET else not_a_number(self, self)
        setting = raw_at(current.held.spot, 0)
        sign = self.form ^ 1
        if self.small == 0 and setting.mode != FLOOR:
            sign = 0
        return fixed(sign, self.small, self.tens) if self.small >= 0 else fixed_now(sign, self.big, self.tens)

    def __pos__(self) -> "Decimal":
        if self.form > 1:
            return self if self.form < QUIET else not_a_number(self, self)
        setting = raw_at(current.held.spot, 0)
        sign = 0 if self.small == 0 and setting.mode != FLOOR else self.form
        return fixed(sign, self.small, self.tens) if self.small >= 0 else fixed_now(sign, self.big, self.tens)

    def __abs__(self) -> "Decimal":
        return -self if self.form & 1 == 1 else +self

    def __add__(self, other: "Decimal | int") -> "Decimal":
        return summed(self, coerced(other), 0)

    def __radd__(self, other: int) -> "Decimal":
        return summed(Decimal(other), self, 0)

    def __sub__(self, other: "Decimal | int") -> "Decimal":
        return summed(self, coerced(other), 1)

    def __rsub__(self, other: int) -> "Decimal":
        return summed(Decimal(other), self, 1)

    def __mul__(self, other: "Decimal | int") -> "Decimal":
        return product(self, coerced(other))

    def __rmul__(self, other: int) -> "Decimal":
        return product(Decimal(other), self)

    def __truediv__(self, other: "Decimal | int") -> "Decimal":
        return ratio(self, coerced(other))

    def __rtruediv__(self, other: int) -> "Decimal":
        return ratio(Decimal(other), self)

    def __floordiv__(self, other: "Decimal | int") -> "Decimal":
        to = coerced(other)
        known = must_divide(self, to, False)
        return exact_ratio(self, to)[0] if known is None else known

    def __rfloordiv__(self, other: int) -> "Decimal":
        return Decimal(other) // self

    def __mod__(self, other: "Decimal | int") -> "Decimal":
        to = coerced(other)
        known = must_divide(self, to, True)
        return whole_ratio(self, to)[1] if known is None else known

    def __rmod__(self, other: int) -> "Decimal":
        return Decimal(other) % self

    def __divmod__(self, other: "Decimal | int") -> tuple["Decimal", "Decimal"]:
        to = coerced(other)
        if to.form < 2 and to.small == 0 and self.form < 2 and self.small != 0:
            raise invalid("InvalidOperation'>, <class 'decimal.DivisionByZero")
        known = must_divide(self, to, to.form < 2 and to.small == 0 and self.form < 2)
        if known is None:
            return whole_ratio(self, to)
        if self.form & NEVER_A_NUMBER == 0 and to.form & NEVER_A_NUMBER == 0:
            raise invalid()
        return known, known

    def __rdivmod__(self, other: int) -> tuple["Decimal", "Decimal"]:
        return divmod(Decimal(other), self)

    def __pow__(self, other: int) -> "Decimal":
        return powered(self, other)

    def __int__(self) -> int:
        if self.form > 1:
            if self.form >= QUIET:
                raise ValueError("cannot convert NaN to integer")
            raise OverflowError("cannot convert Infinity to integer")
        whole = scaled(self, 0, DOWN)
        value = int(whole.digits())
        return -value if self.form & 1 == 1 else value

    def __float__(self) -> float:
        if self.form & LOUD != 0:
            raise ValueError("cannot convert signaling NaN to float")
        if self.form & QUIET != 0:
            return float("-nan") if self.form & 1 == 1 else float("nan")
        return float(self.shown(False))

    def __round__(self, ndigits: int) -> "Decimal":
        return self.quantize(made(0, 1, -ndigits))

    def round__0(self) -> int:
        return int(scaled(self, 0, HALF_EVEN))

    def __floor__(self) -> int:
        return int(scaled(self, 0, FLOOR))

    def __ceil__(self) -> int:
        return int(scaled(self, 0, CEILING))

    def quantize(self, exp: "Decimal | int", rounding: str | None = None, context: Context | None = None) -> "Decimal":
        to = coerced(exp)
        setting = raw_at(current.held.spot, 0) if context is None else raw_at(context.held.spot, 0)
        mode = setting.mode if rounding is None else mode_of(rounding)
        if (self.form | to.form) > 1:
            if (self.form | to.form) & NEVER_A_NUMBER != 0:
                return not_a_number(self, to)
            if self.form < 2 or to.form < 2:
                raise invalid()
            return self
        if to.tens > EMAX or to.tens < 2 - EMAX - setting.prec:
            raise invalid()
        if self.small == 0:
            return made(self.form, 0, to.tens)
        if self.adjusted() > EMAX or self.adjusted() - to.tens + 1 > setting.prec:
            raise invalid()
        whole = scaled(self, to.tens, mode)
        if whole.small < 0 or whole.small >= setting.most:
            if whole.size() > setting.prec:
                raise invalid()
        if whole.adjusted() > EMAX:
            raise invalid()
        return whole

    def normalize(self) -> "Decimal":
        whole = +self
        if whole.form > 1:
            return whole
        if whole.small == 0:
            return made(self.form, 0, 0)
        if whole.small > 0:
            return stripped(whole.form, whole.small, whole.tens, EMAX)
        digits = whole.big
        kept = digits.rstrip("0")
        zeros = min(len(digits) - len(kept), EMAX - whole.tens)
        return made_of(whole.form, digits[: len(digits) - zeros], whole.tens + zeros)

    def to_integral_value(self, rounding: str | None = None) -> "Decimal":
        mode = raw_at(current.held.spot, 0).mode if rounding is None else mode_of(rounding)
        if self.form > 1:
            return self if self.form < QUIET else not_a_number(self, self)
        return self if self.tens >= 0 else scaled(self, 0, mode)

    def to_integral_exact(self, rounding: str | None = None) -> "Decimal":
        return self.to_integral_value(rounding)

    def to_integral(self, rounding: str | None = None) -> "Decimal":
        return self.to_integral_value(rounding)

    def sqrt(self) -> "Decimal":
        setting = raw_at(current.held.spot, 0)
        if self.form & NEVER_A_NUMBER != 0:
            return not_a_number(self, self)
        if self.form < 2 and self.small == 0:
            return fixed(self.form, 0, self.tens >> 1)
        if self.form & 1 == 1:
            raise invalid()
        if self.form > 1:
            return self
        prec = setting.prec + 1
        tens = self.tens >> 1
        limbs = limbs_of(self.digits())
        half = self.size() + 1 >> 1
        if self.tens & 1 == 1:
            limbs = shifted(limbs, 1)
            half = (self.size() >> 1) + 1
        shift = prec - half
        is_exact = True
        if shift >= 0:
            limbs = shifted(limbs, 2 * shift)
        else:
            limbs, rest = divided(limbs, shifted([1], -2 * shift))
            is_exact = not rest
        tens -= shift
        found, is_whole = root(limbs, prec)
        digits = text_of(found)
        if is_exact and is_whole:
            if shift >= 0:
                digits = digits[: max(len(digits) - shift, 0)] or "0"
            else:
                digits += "0" * -shift
            tens += shift
        elif digits.endswith(("0", "5")):
            digits = next_digits(digits)
        return fixed_text(0, digits, tens, setting.prec, HALF_EVEN)

    def fma(self, other: "Decimal | int", third: "Decimal | int") -> "Decimal":
        a = self
        b = coerced(other)
        c = coerced(third)
        if (a.form | b.form | c.form) > 1:
            return a * b + c
        whole = text_of(times(limbs_of(a.digits()), limbs_of(b.digits())))
        return summed(made_of((a.form ^ b.form) & 1, whole, a.tens + b.tens), c, 0)

    def remainder_near(self, other: "Decimal | int") -> "Decimal":
        to = coerced(other)
        known = must_divide(self, to, True)
        if known is not None:
            return known
        if to.form > 1:
            return rounded_now(self)
        whole, rest = exact_ratio(self, to)
        setting = raw_at(current.held.spot, 0)
        if self.adjusted() - to.adjusted() < -1:
            return fixed_by(rest, setting.prec, setting.mode)
        with localcontext(prec=rest.size() + to.size() + abs(rest.tens - to.tens) + 2):
            twice = compared(abs(rest) + abs(rest), abs(to))
            is_odd = whole.small > 0 and whole.small % 2 == 1 or whole.small < 0 and whole.big[-1] in "13579"
            if twice > 0 or twice == 0 and is_odd:
                rest = rest - to if rest.form & 1 == to.form & 1 else rest + to
                if whole.size() == setting.prec and is_odd and whole.digits().strip("9") == "":
                    raise invalid("DivisionImpossible")
        return fixed_by(rest, setting.prec, setting.mode)

    def scaleb(self, other: "Decimal | int") -> "Decimal":
        to = coerced(other)
        if (self.form | to.form) & NEVER_A_NUMBER != 0:
            return not_a_number(self, to)
        if to.tens != 0 or to.form > 1 or abs(int(to)) > 2 * (EMAX + raw_at(current.held.spot, 0).prec):
            raise invalid()
        if self.form > 1:
            return self
        return fixed_now(self.form, self.digits(), self.tens + int(to))

    def max(self, other: "Decimal | int") -> "Decimal":
        return picked(self, coerced(other), 1)

    def min(self, other: "Decimal | int") -> "Decimal":
        return picked(self, coerced(other), -1)

    def adjusted(self) -> int:
        return 0 if self.form > 1 else self.tens + self.size() - 1

    def as_tuple(self) -> DecimalTuple:
        if self.form > 1:
            raise ValueError("as_tuple() gives a text as the exponent of an infinity or a NaN; test is_finite() first")
        return DecimalTuple(self.form, tuple([int(digit) for digit in self.digits()]), self.tens)

    def as_integer_ratio(self) -> tuple[int, int]:
        if self.form > 1:
            if self.form >= QUIET:
                raise ValueError("cannot convert NaN to integer ratio")
            raise OverflowError("cannot convert Infinity to integer ratio")
        if self.small == 0:
            return 0, 1
        digits = self.digits().rstrip("0")
        tens = self.tens + self.size() - len(digits)
        number = int(digits)
        below = 1
        for _ in range(tens):
            number *= 10
        for _ in range(-tens):
            if number % 2 == 0:
                number //= 2
            else:
                below *= 2
            if number % 5 == 0:
                number //= 5
            else:
                below *= 5
        return (-number if self.form == 1 else number), below

    def copy_abs(self) -> "Decimal":
        made = self
        made.form = self.form & ~1
        return made

    def copy_negate(self) -> "Decimal":
        made = self
        made.form = self.form ^ 1
        return made

    def copy_sign(self, other: "Decimal | int") -> "Decimal":
        made = self
        made.form = self.form & ~1 | coerced(other).form & 1
        return made

    def conjugate(self) -> "Decimal":
        return self

    def canonical(self) -> "Decimal":
        return self

    def same_quantum(self, other: "Decimal | int") -> bool:
        to = coerced(other)
        if (self.form | to.form) > 1:
            return self.is_nan() and to.is_nan() or self.is_infinite() and to.is_infinite()
        return self.tens == to.tens

    def is_canonical(self) -> bool:
        return True

    def is_finite(self) -> bool:
        return self.form < 2

    def is_infinite(self) -> bool:
        return self.form & INFINITE != 0

    def is_nan(self) -> bool:
        return self.form & NEVER_A_NUMBER != 0

    def is_qnan(self) -> bool:
        return self.form & QUIET != 0

    def is_snan(self) -> bool:
        return self.form & LOUD != 0

    def is_signed(self) -> bool:
        return self.form & 1 == 1

    def is_zero(self) -> bool:
        return self.form < 2 and self.small == 0

    def is_normal(self) -> bool:
        return self.form < 2 and self.small != 0 and self.adjusted() > -EMAX

    def is_subnormal(self) -> bool:
        return self.form < 2 and self.small != 0 and self.adjusted() <= -EMAX

    @inner
    def sent_out(self) -> PackageObject:
        return package_call(python_class(), [package_of_str(str(self))], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class())

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "Decimal":
        if not Decimal.is_outside(of):
            not_expected(of, wanted)
        return Decimal(str(of))


ZERO: Decimal = Decimal()


def python_class() -> PackageObject:
    return package_part("decimal", "decimal", "Decimal")


def picked(a: Decimal, b: Decimal, way: int) -> Decimal:
    if (a.form | b.form) & NEVER_A_NUMBER != 0:
        if (a.form | b.form) & LOUD != 0:
            raise invalid()
        if a.form & b.form & QUIET != 0:
            return not_a_number(a, b)
        return rounded_now(b if a.form & QUIET != 0 else a)
    which = compared(a, b)
    if which == 0:
        if a.form != b.form:
            which = -1 if a.form & 1 == 1 else 1
        else:
            which = (1 if a.tens > b.tens else -1) * (-1 if a.form & 1 == 1 else 1)
    return rounded_now(a if which * way > 0 else b)
