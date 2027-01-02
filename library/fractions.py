import math

__all__ = ["Fraction"]

MODULUS = 2305843009213693951
INFINITE = 314159
PAST_INT = 9223372036854775808.0


@handle
class Fraction:
    def __init__(
        self,
        numerator: int | float | str | Fraction = 0,
        denominator: int | Fraction | None = None,
        *,
        _coprime: bool = False,
    ) -> None:
        top, bottom = ratio(numerator, denominator, _coprime)
        self._top: int = top
        self._bottom: int = bottom

    @staticmethod
    def from_float(f: int | float) -> Fraction:
        return Fraction(f)

    @property
    def numerator(self) -> int:
        return self._top

    @property
    def denominator(self) -> int:
        return self._bottom

    def as_integer_ratio(self) -> tuple[int, int]:
        return self._top, self._bottom

    def is_integer(self) -> bool:
        return self._bottom == 1

    def limit_denominator(self, max_denominator: int = 1000000) -> Fraction:
        if max_denominator < 1:
            raise ValueError("max_denominator should be at least 1")
        if self._bottom <= max_denominator:
            return made(self._top, self._bottom)
        p0, q0, p1, q1 = 0, 1, 1, 0
        n, d = self._top, self._bottom
        while True:
            a = n // d
            q2 = q0 + a * q1
            if q2 > max_denominator:
                break
            p0, q0, p1, q1 = p1, q1, p0 + a * p1, q2
            n, d = d, n - a * d
        k = (max_denominator - q0) // q1
        near = d * (q0 + k * q1)
        if near <= self._bottom - near:
            return made(p1, q1)
        return made(p0 + k * p1, q0 + k * q1)

    def __hash__(self) -> int:
        found = INFINITE
        if self._bottom % MODULUS != 0:
            found = times_mod(abs(self._top) % MODULUS, pow(self._bottom, -1, MODULUS))
        if self._top < 0:
            found = -found
        return -2 if found == -1 else found

    @inner
    def _plus(self, other: Fraction) -> Fraction:
        g = math.gcd(self._bottom, other._bottom)
        s = self._bottom // g
        t = self._top * (other._bottom // g) + other._top * s
        shared = math.gcd(t, g)
        return made(t // shared, s * (other._bottom // shared))

    @inner
    def _times(self, other: Fraction) -> Fraction:
        g1 = math.gcd(self._top, other._bottom)
        g2 = math.gcd(other._top, self._bottom)
        return made(
            (self._top // g1) * (other._top // g2), (self._bottom // g2) * (other._bottom // g1)
        )

    @inner
    def _over(self, other: Fraction) -> Fraction:
        if other._top == 0:
            raise ZeroDivisionError(f"Fraction({other._bottom}, 0)")
        if other._top < 0:
            return self._times(made(-other._bottom, -other._top))
        return self._times(made(other._bottom, other._top))

    @inner
    def _floor_over(self, other: Fraction) -> int:
        return (self._top * other._bottom) // (self._bottom * other._top)

    @inner
    def _left_over(self, other: Fraction) -> Fraction:
        return Fraction(
            (self._top * other._bottom) % (other._top * self._bottom),
            self._bottom * other._bottom,
        )

    def __add__(self, other: int | Fraction) -> Fraction:
        return self._plus(as_fraction(other))

    def __radd__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other)._plus(self)

    @inner
    def radd__float(self, other: float) -> float:
        return float(self) + other

    @inner
    def add__float(self, other: float) -> float:
        return float(self) + other

    def __sub__(self, other: int | Fraction) -> Fraction:
        return self._plus(-as_fraction(other))

    def __rsub__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other)._plus(-self)

    @inner
    def sub__float(self, other: float) -> float:
        return float(self) - other

    @inner
    def rsub__float(self, other: float) -> float:
        return other - float(self)

    def __mul__(self, other: int | Fraction) -> Fraction:
        return self._times(as_fraction(other))

    def __rmul__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other)._times(self)

    @inner
    def rmul__float(self, other: float) -> float:
        return float(self) * other

    @inner
    def mul__float(self, other: float) -> float:
        return float(self) * other

    def __truediv__(self, other: int | Fraction) -> Fraction:
        return self._over(as_fraction(other))

    def __rtruediv__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other)._over(self)

    @inner
    def truediv__float(self, other: float) -> float:
        return float(self) / other

    @inner
    def rtruediv__float(self, other: float) -> float:
        return other / float(self)

    def __floordiv__(self, other: int | Fraction) -> int:
        return self._floor_over(as_fraction(other))

    def __rfloordiv__(self, other: int | Fraction) -> int:
        return as_fraction(other)._floor_over(self)

    @inner
    def floordiv__float(self, other: float) -> float:
        return float(self) // other

    @inner
    def rfloordiv__float(self, other: float) -> float:
        return other // float(self)

    def __mod__(self, other: int | Fraction) -> Fraction:
        return self._left_over(as_fraction(other))

    def __rmod__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other)._left_over(self)

    @inner
    def mod__float(self, other: float) -> float:
        return float(self) % other

    @inner
    def rmod__float(self, other: float) -> float:
        return other % float(self)

    def __divmod__(self, other: int | Fraction) -> tuple[int, Fraction]:
        by = as_fraction(other)
        return self._floor_over(by), self._left_over(by)

    @inner
    def divmod__float(self, other: float) -> tuple[float, float]:
        return divmod(float(self), other)

    def __pow__(self, other: int) -> Fraction:
        if other >= 0:
            return made(self._top**other, self._bottom**other)
        if self._top == 0:
            raise ZeroDivisionError("Fraction(1, 0)")
        if self._top < 0:
            return made((-self._bottom) ** -other, (-self._top) ** -other)
        return made(self._bottom**-other, self._top**-other)

    @inner
    def pow__float(self, other: float) -> float:
        return float(self) ** other

    def __neg__(self) -> Fraction:
        return made(-self._top, self._bottom)

    def __pos__(self) -> Fraction:
        return made(self._top, self._bottom)

    def __abs__(self) -> Fraction:
        return made(abs(self._top), self._bottom)

    def __bool__(self) -> bool:
        return self._top != 0

    def __int__(self) -> int:
        return -(-self._top // self._bottom) if self._top < 0 else self._top // self._bottom

    def __trunc__(self) -> int:
        return int(self)

    def __floor__(self) -> int:
        return self._top // self._bottom

    def __ceil__(self) -> int:
        return -(-self._top // self._bottom)

    def __float__(self) -> float:
        return self._top / self._bottom

    def round__0(self) -> int:
        below, rest = divmod(self._top, self._bottom)
        room = self._bottom - rest
        if rest > room or (rest == room and below % 2 == 1):
            return below + 1
        return below

    def __round__(self, ndigits: int) -> Fraction:
        shift = 10 ** abs(ndigits)
        if ndigits > 0:
            return Fraction(self._times(made(shift, 1)).round__0(), shift)
        return made(self._over(made(shift, 1)).round__0() * shift, 1)

    def __eq__(self, other: int | float | Fraction) -> bool:
        return not is_nan(other) and compared(self, other) == 0

    def __lt__(self, other: int | float | Fraction) -> bool:
        return not is_nan(other) and compared(self, other) < 0

    def __le__(self, other: int | float | Fraction) -> bool:
        return not is_nan(other) and compared(self, other) <= 0

    def __gt__(self, other: int | float | Fraction) -> bool:
        return not is_nan(other) and compared(self, other) > 0

    def __ge__(self, other: int | float | Fraction) -> bool:
        return not is_nan(other) and compared(self, other) >= 0

    def __str__(self) -> str:
        return str(self._top) if self._bottom == 1 else f"{self._top}/{self._bottom}"

    def __repr__(self) -> str:
        return f"Fraction({self._top}, {self._bottom})"

    def __format__(self, format_spec: str) -> str:
        return formatted(self, format_spec)

    @inner
    def sent_out(self) -> PackageObject:
        return package_call(python_class(), [package_of_int(self._top), package_of_int(self._bottom)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class())

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> Fraction:
        if not Fraction.is_outside(of):
            not_expected(of, wanted)
        return made(int(package_read(of, "numerator")), int(package_read(of, "denominator")))


def python_class() -> PackageObject:
    return package_part("fractions", "fractions", "Fraction")


def made(top: int, bottom: int) -> Fraction:
    return Fraction(top, bottom, _coprime=True)


def as_fraction(x: int | Fraction) -> Fraction:
    if isinstance(x, int):
        return made(x, 1)
    return made(x._top, x._bottom)


def lowest(top: int, bottom: int) -> tuple[int, int]:
    if bottom == 0:
        raise ZeroDivisionError(f"Fraction({top}, 0)")
    g = math.gcd(top, bottom)
    if bottom < 0:
        g = -g
    return top // g, bottom // g


def ratio(
    numerator: int | float | str | Fraction, denominator: int | Fraction | None, coprime: bool
) -> tuple[int, int]:
    if denominator is None:
        return ratio_of(numerator)
    if isinstance(numerator, int):
        top, under = numerator, 1
    elif isinstance(numerator, Fraction):
        top, under = numerator._top, numerator._bottom
    else:
        raise TypeError("both arguments should be Rational instances")
    if isinstance(denominator, int):
        return (top, denominator) if coprime else lowest(top, denominator * under)
    return lowest(top * denominator._bottom, denominator._top * under)


def ratio_of(value: int | float | str | Fraction) -> tuple[int, int]:
    if isinstance(value, int):
        return value, 1
    if isinstance(value, float):
        return value.as_integer_ratio()
    if isinstance(value, Fraction):
        return value._top, value._bottom
    found = parsed(value)
    if found is None:
        raise ValueError(f"Invalid literal for Fraction: {value!r}")
    top, bottom = found
    return lowest(top, bottom)


def digits_end(text: str, start: int) -> int:
    end = start
    while end < len(text):
        if text[end] == "_":
            if end == start or text[end - 1] == "_":
                break
        elif not text[end].isdecimal():
            break
        end += 1
    if end > start and text[end - 1] == "_":
        end -= 1
    return end


def blanks_end(text: str, start: int) -> int:
    end = start
    while end < len(text) and text[end].isspace():
        end += 1
    return end


def parsed(text: str) -> tuple[int, int] | None:
    body = text.strip()
    start = 1 if body[:1] in ("-", "+") else 0
    end = digits_end(body, start)
    slash = blanks_end(body, end)
    if end > start and body[slash : slash + 1] == "/":
        found = with_denominator(body[start:end], body, blanks_end(body, slash + 1))
    else:
        found = with_exponent(body, start, end)
    if found is None:
        return None
    top, bottom = found
    return (-top if body.startswith("-") else top), bottom


def with_denominator(top: str, text: str, start: int) -> tuple[int, int] | None:
    end = digits_end(text, start)
    if end == start or end != len(text):
        return None
    return int(top), int(text[start:end])


def with_exponent(text: str, start: int, end: int) -> tuple[int, int] | None:
    digits, places, at = text[start:end], 0, end
    if text[end : end + 1] == ".":
        at = digits_end(text, end + 1)
        part = text[end + 1 : at].replace("_", "")
        digits, places = digits + part, len(part)
    power = exponent_of(text, at)
    if digits == "" or power is None:
        return None
    shift = power - places
    if shift < 0:
        return int(digits), 10**-shift
    return int(digits) * 10**shift, 1


def exponent_of(text: str, at: int) -> int | None:
    if at == len(text):
        return 0
    if text[at] not in ("e", "E"):
        return None
    sign = text[at + 1 : at + 2]
    start = at + 2 if sign in ("-", "+") else at + 1
    end = digits_end(text, start)
    if end == start or end != len(text):
        return None
    power = int(text[start:end])
    return -power if sign == "-" else power


def times_mod(a: int, b: int) -> int:
    found, step, left = 0, a, b
    while left > 0:
        if left % 2 == 1:
            found = (found + step) % MODULUS
        step = step * 2 % MODULUS
        left //= 2
    return found


def is_nan(x: int | float | Fraction) -> bool:
    return isinstance(x, float) and math.isnan(x)


def compared(f: Fraction, other: int | float | Fraction) -> int:
    if isinstance(other, int):
        return order(f._top, f._bottom, other, 1)
    if isinstance(other, float):
        return against(f._top, f._bottom, other)
    return order(f._top, f._bottom, other._top, other._bottom)


def order(top: int, bottom: int, other_top: int, other_bottom: int) -> int:
    n, d, m, e = top, bottom, other_top, other_bottom
    while True:
        p, q = n // d, m // e
        if p != q:
            return -1 if p < q else 1
        r, s = n % d, m % e
        if r == 0 or s == 0:
            return int(r != 0) - int(s != 0)
        n, d, m, e = e, s, d, r


def against(top: int, bottom: int, x: float) -> int:
    if x < 0.0:
        return -against(-top, bottom, -x)
    if top < 0 or x >= PAST_INT:
        return -1
    whole = int(x)
    below, rest = divmod(top, bottom)
    if below != whole:
        return -1 if below < whole else 1
    part = x - float(whole)
    while part > 0.0 and rest > 0:
        part *= 2.0
        half = part >= 1.0
        if half:
            part -= 1.0
        room = bottom - rest
        above = rest >= room
        rest = rest - room if above else rest + rest
        if above != half:
            return 1 if above else -1
    return int(rest > 0) - int(part > 0.0)


def tenfold(rest: int, bottom: int) -> tuple[int, int]:
    digit, total, room = 0, 0, bottom - rest
    for _ in range(10):
        if total >= room:
            total -= room
            digit += 1
        else:
            total += rest
    return digit, total


def odd(digits: str) -> bool:
    return digits[-1] in ("1", "3", "5", "7", "9")


def increased(digits: str) -> str:
    kept = digits.rstrip("9")
    zeros = "0" * (len(digits) - len(kept))
    if kept == "":
        return "1" + zeros
    return kept[:-1] + str(int(kept[-1]) + 1) + zeros


def rounded(f: Fraction, places: int) -> str:
    below, rest = divmod(abs(f._top), f._bottom)
    digits = str(below)
    if places < 0:
        digits = digits.zfill(1 - places)
        lost, digits = digits[places:], digits[:places]
        half = "5".ljust(-places, "0")
        up = lost > half or (lost == half and (rest > 0 or odd(digits)))
        return increased(digits) if up else digits
    for _ in range(places):
        digit, rest = tenfold(rest, f._bottom)
        digits += str(digit)
    room = f._bottom - rest
    return increased(digits) if rest > room or (rest == room and odd(digits)) else digits


def magnitude(f: Fraction) -> int:
    below, rest = divmod(abs(f._top), f._bottom)
    if below > 0:
        return len(str(below))
    size = 0
    while True:
        digit, rest = tenfold(rest, f._bottom)
        if digit > 0:
            return size
        size -= 1


def figured(f: Fraction, figures: int) -> tuple[str, int]:
    if f._top == 0:
        return "0", 1 - figures
    size = magnitude(f)
    digits = rounded(f, figures - size).lstrip("0")
    if len(digits) > figures:
        return digits[:-1], size - figures + 1
    return digits, size - figures


def allowed_at(text: str, at: int, allowed: str) -> str:
    found = text[at : at + 1]
    return found if found != "" and found in allowed else ""


def number_at(text: str, at: int) -> str:
    end = at
    while allowed_at(text, end, "0123456789") != "":
        end += 1
    return text[at:end]


def plain_number(digits: str) -> bool:
    return True


class Layout:
    def __init__(self, spec: str, general: bool) -> None:
        at = 2 if allowed_at(spec, 1, "<>=^") != "" else len(allowed_at(spec, 0, "<>=^"))
        fill = spec[0] if at == 2 else " "
        align = "" if at == 0 else spec[at - 1]
        sign = allowed_at(spec, at, "-+ ")
        at += len(sign)
        unsigned = "" if general else allowed_at(spec, at, "z")
        at += len(unsigned)
        alt = allowed_at(spec, at, "#")
        at += len(alt)
        followed = allowed_at(spec, at + 1, "0123456789") != ""
        zero = allowed_at(spec, at, "0") if followed and not general else ""
        at += len(zero)
        width = number_at(spec, at)
        at += len(width)
        group = allowed_at(spec, at, ",_")
        at += len(group)
        pointed = not general and allowed_at(spec, at, ".") != ""
        precision = number_at(spec, at + 1) if pointed else ""
        at += len(precision) + int(pointed)
        part_group = allowed_at(spec, at, ",_") if pointed else ""
        at += len(part_group)
        kind = "" if general else allowed_at(spec, at, "eEfFgG%")
        self.fill: str = fill
        self.align: str = align
        self.sign: str = sign
        self.unsigned: str = unsigned
        self.alt: str = alt
        self.zero: str = zero
        self.width: str = width
        self.group: str = group
        self.pointed: bool = pointed
        self.precision: str = precision
        self.part_group: str = part_group
        self.kind: str = kind
        self.whole: bool = at + len(kind) == len(spec) and general == (kind == "")

    def valid(self, general: bool) -> bool:
        if not self.whole or not plain_number(self.precision):
            return False
        if general:
            return self.width in ("", "0") or not self.width.startswith("0")
        return plain_number(self.width) and not (self.pointed and self.precision + self.part_group == "")

    def padded(self, negative: bool, body: str) -> str:
        sign = "-" if negative else "" if self.sign == "-" else self.sign
        space = self.fill * (int(self.width or "0") - len(sign) - len(body))
        if self.align == "<":
            return sign + body + space
        if self.align == "=":
            return sign + space + body
        half = len(space) // 2 if self.align == "^" else len(space)
        return space[:half] + sign + body + space[half:]


def grouped(digits: str, separator: str) -> str:
    if separator == "":
        return digits
    first = 1 + (len(digits) - 1) % 3
    return digits[:first] + "".join([separator + digits[at : at + 3] for at in range(first, len(digits), 3)])


def formatted(f: Fraction, spec: str) -> str:
    if spec == "":
        return str(f)
    general = Layout(spec, True)
    if general.valid(True):
        body = grouped(str(abs(f._top)), general.group)
        if f._bottom > 1 or general.alt != "":
            body += "/" + grouped(str(f._bottom), general.group)
        return general.padded(f._top < 0, body)
    layout = Layout(spec, False)
    guessed = layout.align != "" and layout.zero != ""
    if not layout.valid(False) or guessed:
        raise ValueError(f"Invalid format specifier {spec!r} for object of type 'Fraction'")
    return styled(f, layout)


def styled(f: Fraction, layout: Layout) -> str:
    kind = layout.kind
    precision = int(layout.precision or "6")
    if kind in "fF%":
        point, tail = precision, "%" if kind == "%" else ""
        digits = rounded(f, precision + 2 * len(tail))
    else:
        figures = max(precision, 1) if kind in "gG" else precision + 1
        digits, exponent = figured(f, figures)
        scientific = kind in "eE" or exponent > 0 or exponent + figures <= -4
        point = figures - 1 if scientific else -exponent
        tail = f"{'E' if kind in 'EG' else 'e'}{exponent + point:+03d}" if scientific else ""
    digits = digits.lstrip("0")
    negative = f._top < 0 and (digits != "" or layout.unsigned == "")
    return layout.padded(negative, laid_out(layout, digits.zfill(point + 1), point, tail, negative))


def laid_out(layout: Layout, digits: str, point: int, tail: str, negative: bool) -> str:
    split = len(digits) - point
    leading, part = digits[:split], digits[split:]
    if layout.kind in "gG" and layout.alt == "":
        part = part.rstrip("0")
    dot = "." if part != "" or layout.alt != "" else ""
    if layout.part_group != "":
        part = layout.part_group.join([part[at : at + 3] for at in range(0, len(part), 3)])
    trailing = dot + part + tail
    if layout.zero != "" or (layout.align == "=" and layout.fill == "0"):
        signed = negative or layout.sign in ("+", " ")
        room = int(layout.width or "0") - int(signed) - len(trailing)
        leading = leading.zfill(3 * room // 4 + 1 if layout.group != "" else room)
    return grouped(leading, layout.group) + trailing


__all__ = ["Fraction", "Fraction__from_float"]
