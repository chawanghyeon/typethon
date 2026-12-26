from __future__ import annotations

import math
from typing import Final

PYTHON: Final = 311
MODULUS: Final = 2305843009213693951
INFINITE: Final = 314159
PAST_INT: Final = 9223372036854775808.0


class Fraction:
    def __init__(
        self,
        numerator: int | float | str | Fraction = 0,
        denominator: int | Fraction | None = None,
        *,
        ttw__coprime: bool = False,
    ) -> None:
        top, bottom = ratio(numerator, denominator, ttw__coprime)
        self.ttw__top: int = top
        self.ttw__bottom: int = bottom

    @property
    def numerator(self) -> int:
        return self.ttw__top

    @property
    def denominator(self) -> int:
        return self.ttw__bottom

    def as_integer_ratio(self) -> tuple[int, int]:
        return self.ttw__top, self.ttw__bottom

    def is_integer(self) -> bool:
        return self.ttw__bottom == 1

    def limit_denominator(self, max_denominator: int = 1000000) -> Fraction:
        if max_denominator < 1:
            raise ValueError("max_denominator should be at least 1")
        if self.ttw__bottom <= max_denominator:
            return made(self.ttw__top, self.ttw__bottom)
        p0, q0, p1, q1 = 0, 1, 1, 0
        n, d = self.ttw__top, self.ttw__bottom
        while True:
            a = n // d
            q2 = q0 + a * q1
            if q2 > max_denominator:
                break
            p0, q0, p1, q1 = p1, q1, p0 + a * p1, q2
            n, d = d, n - a * d
        k = (max_denominator - q0) // q1
        near = d * (q0 + k * q1)
        if near <= self.ttw__bottom - near:
            return made(p1, q1)
        return made(p0 + k * p1, q0 + k * q1)

    def ttw__hash_value(self) -> int:
        found = INFINITE
        if self.ttw__bottom % MODULUS != 0:
            found = times_mod(abs(self.ttw__top) % MODULUS, pow(self.ttw__bottom, -1, MODULUS))
        if self.ttw__top < 0:
            found = -found
        return -2 if found == -1 else found

    def ttw__plus(self, other: Fraction) -> Fraction:
        g = math.gcd(self.ttw__bottom, other.ttw__bottom)
        s = self.ttw__bottom // g
        t = self.ttw__top * (other.ttw__bottom // g) + other.ttw__top * s
        shared = math.gcd(t, g)
        return made(t // shared, s * (other.ttw__bottom // shared))

    def ttw__times(self, other: Fraction) -> Fraction:
        g1 = math.gcd(self.ttw__top, other.ttw__bottom)
        g2 = math.gcd(other.ttw__top, self.ttw__bottom)
        return made(
            (self.ttw__top // g1) * (other.ttw__top // g2), (self.ttw__bottom // g2) * (other.ttw__bottom // g1)
        )

    def ttw__over(self, other: Fraction) -> Fraction:
        if other.ttw__top == 0:
            sign = 0 if self.ttw__top == 0 else -1 if self.ttw__top < 0 else 1
            raise ZeroDivisionError(f"Fraction({other.ttw__bottom if PYTHON >= 312 else sign}, 0)")
        if other.ttw__top < 0:
            return self.ttw__times(made(-other.ttw__bottom, -other.ttw__top))
        return self.ttw__times(made(other.ttw__bottom, other.ttw__top))

    def ttw__floor_over(self, other: Fraction) -> int:
        return (self.ttw__top * other.ttw__bottom) // (self.ttw__bottom * other.ttw__top)

    def ttw__left_over(self, other: Fraction) -> Fraction:
        return Fraction(
            (self.ttw__top * other.ttw__bottom) % (other.ttw__top * self.ttw__bottom),
            self.ttw__bottom * other.ttw__bottom,
        )

    def __add__(self, other: int | Fraction) -> Fraction:
        return self.ttw__plus(as_fraction(other))

    def __radd__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other).ttw__plus(self)

    def ttw__add_float(self, other: float) -> float:
        return float(self) + other

    def __sub__(self, other: int | Fraction) -> Fraction:
        return self.ttw__plus(-as_fraction(other))

    def __rsub__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other).ttw__plus(-self)

    def ttw__sub_float(self, other: float) -> float:
        return float(self) - other

    def ttw__rsub_float(self, other: float) -> float:
        return other - float(self)

    def __mul__(self, other: int | Fraction) -> Fraction:
        return self.ttw__times(as_fraction(other))

    def __rmul__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other).ttw__times(self)

    def ttw__mul_float(self, other: float) -> float:
        return float(self) * other

    def __truediv__(self, other: int | Fraction) -> Fraction:
        return self.ttw__over(as_fraction(other))

    def __rtruediv__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other).ttw__over(self)

    def ttw__div_float(self, other: float) -> float:
        return float(self) / other

    def ttw__rdiv_float(self, other: float) -> float:
        return other / float(self)

    def __floordiv__(self, other: int | Fraction) -> int:
        return self.ttw__floor_over(as_fraction(other))

    def __rfloordiv__(self, other: int | Fraction) -> int:
        return as_fraction(other).ttw__floor_over(self)

    def ttw__floor_float(self, other: float) -> float:
        return float(self) // other

    def ttw__rfloor_float(self, other: float) -> float:
        return other // float(self)

    def __mod__(self, other: int | Fraction) -> Fraction:
        return self.ttw__left_over(as_fraction(other))

    def __rmod__(self, other: int | Fraction) -> Fraction:
        return as_fraction(other).ttw__left_over(self)

    def ttw__mod_float(self, other: float) -> float:
        return float(self) % other

    def ttw__rmod_float(self, other: float) -> float:
        return other % float(self)

    def __divmod__(self, other: int | Fraction) -> tuple[int, Fraction]:
        by = as_fraction(other)
        return self.ttw__floor_over(by), self.ttw__left_over(by)

    def ttw__divmod_float(self, other: float) -> tuple[float, float]:
        return divmod(float(self), other)

    def __pow__(self, other: int) -> Fraction:
        if other >= 0:
            return made(self.ttw__top**other, self.ttw__bottom**other)
        if self.ttw__top == 0:
            raise ZeroDivisionError("Fraction(1, 0)")
        if self.ttw__top < 0:
            return made((-self.ttw__bottom) ** -other, (-self.ttw__top) ** -other)
        return made(self.ttw__bottom**-other, self.ttw__top**-other)

    def ttw__pow_float(self, other: float) -> float:
        return float(self) ** other

    def __neg__(self) -> Fraction:
        return made(-self.ttw__top, self.ttw__bottom)

    def __pos__(self) -> Fraction:
        return made(self.ttw__top, self.ttw__bottom)

    def __abs__(self) -> Fraction:
        return made(abs(self.ttw__top), self.ttw__bottom)

    def __bool__(self) -> bool:
        return self.ttw__top != 0

    def __int__(self) -> int:
        return -(-self.ttw__top // self.ttw__bottom) if self.ttw__top < 0 else self.ttw__top // self.ttw__bottom

    def __trunc__(self) -> int:
        return int(self)

    def __floor__(self) -> int:
        return self.ttw__top // self.ttw__bottom

    def __ceil__(self) -> int:
        return -(-self.ttw__top // self.ttw__bottom)

    def __float__(self) -> float:
        return self.ttw__top / self.ttw__bottom

    def __round__(self) -> int:
        below, rest = divmod(self.ttw__top, self.ttw__bottom)
        room = self.ttw__bottom - rest
        if rest > room or (rest == room and below % 2 == 1):
            return below + 1
        return below

    def ttw__round_to(self, ndigits: int) -> Fraction:
        shift = 10 ** abs(ndigits)
        if ndigits > 0:
            return Fraction(round(self.ttw__times(made(shift, 1))), shift)
        return made(round(self.ttw__over(made(shift, 1))) * shift, 1)

    def __eq__(self, other: Fraction) -> bool:
        return self.ttw__top == other.ttw__top and self.ttw__bottom == other.ttw__bottom

    def ttw__equals_int(self, other: int) -> bool:
        return self.ttw__bottom == 1 and self.ttw__top == other

    def ttw__equals_float(self, other: float) -> bool:
        return not math.isnan(other) and against(self.ttw__top, self.ttw__bottom, other) == 0

    def __lt__(self, other: Fraction) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other.ttw__top, other.ttw__bottom) < 0

    def ttw__less_int(self, other: int) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other, 1) < 0

    def ttw__less_float(self, other: float) -> bool:
        return not math.isnan(other) and against(self.ttw__top, self.ttw__bottom, other) < 0

    def __le__(self, other: Fraction) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other.ttw__top, other.ttw__bottom) <= 0

    def ttw__most_int(self, other: int) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other, 1) <= 0

    def ttw__most_float(self, other: float) -> bool:
        return not math.isnan(other) and against(self.ttw__top, self.ttw__bottom, other) <= 0

    def __gt__(self, other: Fraction) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other.ttw__top, other.ttw__bottom) > 0

    def ttw__more_int(self, other: int) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other, 1) > 0

    def ttw__more_float(self, other: float) -> bool:
        return not math.isnan(other) and against(self.ttw__top, self.ttw__bottom, other) > 0

    def __ge__(self, other: Fraction) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other.ttw__top, other.ttw__bottom) >= 0

    def ttw__least_int(self, other: int) -> bool:
        return order(self.ttw__top, self.ttw__bottom, other, 1) >= 0

    def ttw__least_float(self, other: float) -> bool:
        return not math.isnan(other) and against(self.ttw__top, self.ttw__bottom, other) >= 0

    def __str__(self) -> str:
        return str(self.ttw__top) if self.ttw__bottom == 1 else f"{self.ttw__top}/{self.ttw__bottom}"

    def __repr__(self) -> str:
        return f"Fraction({self.ttw__top}, {self.ttw__bottom})"

    def __format__(self, format_spec: str) -> str:
        return formatted(self, format_spec)


def Fraction__from_float(f: int | float) -> Fraction:
    return Fraction(f)


def made(top: int, bottom: int) -> Fraction:
    return Fraction(top, bottom, ttw__coprime=True)


def as_fraction(x: int | Fraction) -> Fraction:
    if isinstance(x, int):
        return made(x, 1)
    return made(x.ttw__top, x.ttw__bottom)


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
        top, under = numerator.ttw__top, numerator.ttw__bottom
    else:
        raise TypeError("both arguments should be Rational instances")
    if isinstance(denominator, int):
        return (top, denominator) if coprime else lowest(top, denominator * under)
    return lowest(top * denominator.ttw__bottom, denominator.ttw__top * under)


def ratio_of(value: int | float | str | Fraction) -> tuple[int, int]:
    if isinstance(value, int):
        return value, 1
    if isinstance(value, float):
        return value.as_integer_ratio()
    if isinstance(value, Fraction):
        return value.ttw__top, value.ttw__bottom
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
    while PYTHON >= 312 and end < len(text) and text[end].isspace():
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
    below, rest = divmod(abs(f.ttw__top), f.ttw__bottom)
    digits = str(below)
    if places < 0:
        digits = digits.zfill(1 - places)
        lost, digits = digits[places:], digits[:places]
        half = "5".ljust(-places, "0")
        up = lost > half or (lost == half and (rest > 0 or odd(digits)))
        return increased(digits) if up else digits
    for _ in range(places):
        digit, rest = tenfold(rest, f.ttw__bottom)
        digits += str(digit)
    room = f.ttw__bottom - rest
    return increased(digits) if rest > room or (rest == room and odd(digits)) else digits


def magnitude(f: Fraction) -> int:
    below, rest = divmod(abs(f.ttw__top), f.ttw__bottom)
    if below > 0:
        return len(str(below))
    size = 0
    while True:
        digit, rest = tenfold(rest, f.ttw__bottom)
        if digit > 0:
            return size
        size -= 1


def figured(f: Fraction, figures: int) -> tuple[str, int]:
    if f.ttw__top == 0:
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
    return PYTHON >= 314 or digits in ("", "0") or not digits.startswith("0")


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
        part_group = allowed_at(spec, at, ",_") if pointed and PYTHON >= 314 else ""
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
    if PYTHON < 312:
        raise TypeError("unsupported format string passed to Fraction.__format__")
    general = Layout(spec, True)
    if PYTHON >= 313 and general.valid(True):
        body = grouped(str(abs(f.ttw__top)), general.group)
        if f.ttw__bottom > 1 or general.alt != "":
            body += "/" + grouped(str(f.ttw__bottom), general.group)
        return general.padded(f.ttw__top < 0, body)
    layout = Layout(spec, False)
    guessed = layout.align != "" and layout.zero != ""
    if not layout.valid(False) or guessed:
        why = "; can't use explicit alignment when zero-padding" if PYTHON < 313 and layout.valid(False) else ""
        raise ValueError(f"Invalid format specifier {spec!r} for object of type 'Fraction'{why}")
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
    negative = f.ttw__top < 0 and (digits != "" or layout.unsigned == "")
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
    if layout.zero != "" or (PYTHON >= 313 and layout.align == "=" and layout.fill == "0"):
        signed = negative or layout.sign in ("+", " ")
        room = int(layout.width or "0") - int(signed) - len(trailing)
        leading = leading.zfill(3 * room // 4 + 1 if layout.group != "" else room)
    return grouped(leading, layout.group) + trailing


__all__ = ["Fraction", "Fraction__from_float"]
