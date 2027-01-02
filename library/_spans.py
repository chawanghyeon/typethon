from typing import ClassVar, Self

from typethon import Raw, inout

__all__ = ["DAY", "made_span", "number_in", "python_class", "span_of", "timedelta"]

DAY = 86400000000
FEW = 1000000000
MOST_DAYS = 999999999
SPARE = 4


def span_scaled(span: Raw[int], by: float, divides: bool) -> None: ...


def span_times(span: Raw[int], by: int) -> None: ...


def span_over(span: Raw[int], by: int, rounds: bool) -> None: ...


def span_count(span: Raw[int]) -> int: ...


def span_ratio(days: int, rest: int, days_by: int, rest_by: int) -> float: ...


def must_be_finite(by: float) -> None:
    if by != by:
        raise ValueError("cannot convert NaN to integer ratio")
    if by - by != 0.0:
        raise OverflowError("cannot convert Infinity to integer ratio")


def exact(number: float) -> int:
    if number != number:
        raise ValueError("cannot convert float NaN to integer")
    if number - number != 0.0:
        raise OverflowError("cannot convert float infinity to integer")
    if number < -9e18 or number > 9e18:
        raise OverflowError("Python int too large to convert to C int")
    return int(number)


class Sum:
    def __init__(self) -> None:
        self.days: int = 0
        self.micros: int = 0
        self.left: float = 0.0

    def add(self: inout[Self], count: int, in_day: int) -> None:
        self.days += count // in_day
        self.micros += count % in_day * (DAY // in_day)

    def add_days(self: inout[Self], count: int, each: int) -> None:
        if count > 9000000000000 or count < -9000000000000:
            raise OverflowError("Python int too large to convert to C int")
        self.days += count * each

    def add_part(self: inout[Self], number: float, each: int) -> None:
        part = number * float(each)
        whole = part // 1.0 if part >= 0.0 else -(-part // 1.0)
        self.micros += int(whole)
        self.left += part - whole

    def add_any(self: inout[Self], given: int | float, each: int) -> None:
        if isinstance(given, int) and given > -FEW and given < FEW:
            if each < DAY:
                self.micros += given * each
            else:
                self.days += given * (each // DAY)
        else:
            self.add_rest(given, each)

    @rare
    @inner
    def add_rest(self: inout[Self], given: int | float, each: int) -> None:
        if isinstance(given, int):
            self.add_whole(given, each)
        else:
            self.add_float(given, each)

    def add_whole(self: inout[Self], count: int, each: int) -> None:
        if each >= DAY:
            self.add_days(count, each // DAY)
        else:
            self.add(count, DAY // each)

    def add_float(self: inout[Self], given: float, each: int) -> None:
        count = exact(given)
        self.add_whole(count, each)
        if float(count) != given:
            self.add_part(given - float(count), each)

    @rare
    @inner
    def round_left(self: inout[Self]) -> None:
        whole = round(self.left)
        if abs(self.left - float(whole)) == 0.5:
            odd = self.micros % 2
            whole = 2 * round((self.left + float(odd)) * 0.5) - odd
        self.micros += whole

    def done(self: inout[Self]) -> tuple[int, int]:
        if self.left != 0.0:
            self.round_left()
        days = self.days + self.micros // DAY
        must_fit(days)
        return days, self.micros % DAY


def must_fit(days: int) -> None:
    if days > MOST_DAYS or days < -MOST_DAYS:
        if days > 2147483647 or days < -2147483648:
            raise OverflowError("Python int too large to convert to C int")
        raise OverflowError(f"days={days}; must have magnitude <= 999999999")


def made_span(days: int, rest: int) -> "timedelta":
    must_fit(days)
    made = ZERO
    made.whole, made.rest = days, rest
    return made


def span_of(micros: int) -> "timedelta":
    return made_span(micros // DAY, micros % DAY)


def held(span: "timedelta") -> Raw[int]:
    into: Raw[int] = raw_new(SPARE)
    raw_put(into, 0, span.whole)
    raw_put(into, 1, span.rest)
    return into


def taken(into: Raw[int]) -> "timedelta":
    days, rest = raw_at(into, 0), raw_at(into, 1)
    raw_free(into)
    return made_span(days, rest)


@handle
class timedelta:  # noqa: N801
    min: ClassVar["timedelta"] = timedelta(-MOST_DAYS)
    max: ClassVar["timedelta"] = timedelta(MOST_DAYS, 86399, 999999)
    resolution: ClassVar["timedelta"] = timedelta(0, 0, 1)

    def __init__(
        self,
        days: int | float = 0,
        seconds: int | float = 0,
        microseconds: int | float = 0,
        milliseconds: int | float = 0,
        minutes: int | float = 0,
        hours: int | float = 0,
        weeks: int | float = 0,
    ) -> None:
        self.whole: int = 0
        self.rest: int = 0
        sum = Sum()
        sum.add_any(microseconds, 1)
        sum.add_any(milliseconds, 1000)
        sum.add_any(seconds, 1000000)
        sum.add_any(minutes, 60000000)
        sum.add_any(hours, 3600000000)
        sum.add_any(days, DAY)
        sum.add_any(weeks, 7 * DAY)
        self.whole, self.rest = sum.done()

    @property
    def days(self) -> int:
        return self.whole

    @property
    def seconds(self) -> int:
        return self.rest // 1000000

    @property
    def microseconds(self) -> int:
        return self.rest % 1000000

    def total_seconds(self) -> float:
        if self.whole > -100000 and self.whole < 100000:
            return float(self.whole * DAY + self.rest) / 1000000.0
        return span_ratio(self.whole, self.rest, 0, 1000000)

    def __add__(self, other: "timedelta") -> "timedelta":
        rest = self.rest + other.rest
        return made_span(self.whole + other.whole + rest // DAY, rest % DAY)

    def __sub__(self, other: "timedelta") -> "timedelta":
        rest = self.rest - other.rest
        return made_span(self.whole - other.whole + rest // DAY, rest % DAY)

    def __neg__(self) -> "timedelta":
        return made_span(-self.whole + -self.rest // DAY, -self.rest % DAY)

    def __pos__(self) -> "timedelta":
        return self

    def __abs__(self) -> "timedelta":
        return -self if self.whole < 0 else self

    def __bool__(self) -> bool:
        return self.whole != 0 or self.rest != 0

    def __mul__(self, other: int | float) -> "timedelta":
        if isinstance(other, float):
            must_be_finite(other)
        into = held(self)
        if isinstance(other, int):
            span_times(into, other)
        else:
            span_scaled(into, other, False)
        return taken(into)

    def __rmul__(self, other: int | float) -> "timedelta":
        return self * other

    def __truediv__(self, other: int | float) -> "timedelta":
        if other == 0:
            raise ZeroDivisionError("division by zero")
        if isinstance(other, float):
            must_be_finite(other)
        into = held(self)
        if isinstance(other, int):
            span_over(into, other, True)
        else:
            span_scaled(into, other, True)
        return taken(into)

    def __rtruediv__(self, other: "timedelta") -> float:
        if not self:
            raise ZeroDivisionError("division by zero")
        return span_ratio(other.whole, other.rest, self.whole, self.rest)

    def __floordiv__(self, other: int) -> "timedelta":
        if other == 0:
            raise ZeroDivisionError("division by zero")
        into = held(self)
        span_over(into, other, False)
        return taken(into)

    def __rfloordiv__(self, other: "timedelta") -> int:
        count, _ = other.__divmod__(self)
        return count

    def __mod__(self, other: "timedelta") -> "timedelta":
        if not other:
            raise ZeroDivisionError("division by zero")
        into = held(self)
        raw_put(into, 2, other.whole)
        raw_put(into, 3, other.rest)
        span_count(into)
        return taken(into)

    def __divmod__(self, other: "timedelta") -> tuple[int, "timedelta"]:
        if not other:
            raise ZeroDivisionError("division by zero")
        into = held(self)
        raw_put(into, 2, other.whole)
        raw_put(into, 3, other.rest)
        count = span_count(into)
        is_wrong = raw_at(into, 2) != 0
        left = taken(into)
        if is_wrong:
            raise OverflowError("integer result does not fit in 64 bits")
        return count, left

    def __eq__(self, other: "timedelta") -> bool:
        return self.whole == other.whole and self.rest == other.rest

    def __lt__(self, other: "timedelta") -> bool:
        return self.whole < other.whole or self.whole == other.whole and self.rest < other.rest

    def __le__(self, other: "timedelta") -> bool:
        return self.whole < other.whole or self.whole == other.whole and self.rest <= other.rest

    def __hash__(self) -> int:
        return hash((self.whole, self.rest))

    def __str__(self) -> str:
        minutes, seconds = self.seconds // 60, self.seconds % 60
        plural = "" if abs(self.whole) == 1 else "s"
        days = f"{self.whole} day{plural}, " if self.whole != 0 else ""
        part = f".{self.microseconds:06d}" if self.microseconds != 0 else ""
        return f"{days}{minutes // 60}:{minutes % 60:02d}:{seconds:02d}{part}"

    def __repr__(self) -> str:
        parts = [("days", self.whole), ("seconds", self.seconds), ("microseconds", self.microseconds)]
        shown = [f"{name}={count}" for name, count in parts if count != 0]
        return f"datetime.timedelta({', '.join(shown) or '0'})"

    @inner
    def sent_out(self) -> PackageObject:
        parts = [self.whole, self.seconds, self.microseconds]
        return package_call(python_class("timedelta"), [package_of_int(part) for part in parts], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("timedelta"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "timedelta":
        if not timedelta.is_outside(of):
            not_expected(of, wanted)
        rest = number_in(of, "seconds") * 1000000 + number_in(of, "microseconds")
        return made_span(number_in(of, "days"), rest)


ZERO: timedelta = timedelta()


def python_class(name: str) -> PackageObject:
    return package_part("datetime", "datetime", name)


def number_in(of: PackageObject, name: str) -> int:
    return int_of_package(package_read(of, name), "int")
