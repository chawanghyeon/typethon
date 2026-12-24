import copy
import math
from fractions import Fraction


def attempt(text: str) -> str:
    try:
        return repr(Fraction(text))
    except (ValueError, ZeroDivisionError) as error:
        return f"{type(error).__name__}: {error}"


def show_parsing() -> None:
    good = ["3", "-3/6", " +7/14 ", "0.125", "-.5", "2.", "1e3", "1.5E-2", "1_000/3", "1 / 2", "5.e1"]
    for text in [*good, "1__0", "", "x", "1/", "3/0", "1/-2", ".", "-"]:
        print(repr(text), attempt(text))


def show_construction() -> None:
    print(Fraction(), Fraction(5), Fraction(6, -8), Fraction(0, 7), Fraction(0.75), Fraction(-2.5))
    print(Fraction(Fraction(3, 4)), Fraction(Fraction(3, 4), 2), Fraction(3, Fraction(3, 4)))
    print(repr(Fraction(10, 4)), str(Fraction(10, 5)), f"{Fraction(1, 3)}", f"{Fraction(1, 3)!r}")
    print(format(Fraction(2, 3)), "{}".format(Fraction(4, 6)))
    half = Fraction(1, 2)
    print(half.numerator, half.denominator, half.as_integer_ratio(), Fraction.from_float(0.1))
    try:
        print(Fraction(1, 0))
    except ZeroDivisionError as error:
        print(error)
    try:
        print(Fraction(math.nan))
    except ValueError as error:
        print(error)
    try:
        print(half.limit_denominator(0))
    except ValueError as error:
        print(error)
    print(Fraction(3.141592653589793).limit_denominator(1000), Fraction("0.333333").limit_denominator(10))
    print(half.limit_denominator(), Fraction(-7, 1000).limit_denominator(100))


def show_operators() -> None:
    a, b = Fraction(3, 4), Fraction(-5, 6)
    print(a + b, a - b, a * b, a / b, a // b, a % b, divmod(a, b))
    print(a + 1, 1 + a, a - 1, 1 - a, a * 2, 2 * a, a / 2, 2 / a, a // 2, 2 // a, a % 2, 2 % a, divmod(a, 2))
    print(a + 0.5, 0.5 + a, a - 0.5, 0.5 - a, a * 0.5, 0.5 * a, a / 0.5, 0.5 / a, a // 0.5, 2.0 // a, a % 0.5, 2.0 % a)
    print(a**2, a**0, a**-2, b**-3, a**0.5, -a, +a, abs(b))
    total = Fraction(0)
    for k in range(1, 6):
        total += Fraction(1, k)
    total *= 2
    total -= 1
    weight = 0.5
    weight += total
    weight *= Fraction(1, 2)
    print(weight)
    print(total, bool(total), bool(Fraction(0)), "zero" if not Fraction(0, 3) else "not zero")
    big = Fraction(4611686018427387904, 3)
    print(big * Fraction(3, 4611686018427387904), big / 4611686018427387904, big + Fraction(1, 3))
    for divisor in (0, 1):
        try:
            print(a / divisor)
        except ZeroDivisionError as error:
            print(error)
    try:
        print(Fraction(0) ** -1)
    except ZeroDivisionError as error:
        print(error)
    try:
        print(a // Fraction(0))
    except ZeroDivisionError:
        print("no floor by zero")


def show_comparisons() -> None:
    a, b = Fraction(1, 3), Fraction(2, 6)
    print(a == b, a != b, a < b, a <= b, a > b, a >= b)
    print(a < 1, 1 > a, a == 1, Fraction(4, 2) == 2, 2 == Fraction(4, 2), a != 0, 0 != a, a >= 1, 1 <= a)
    print(a < 0.5, 0.5 > a, a == 0.5, Fraction(1, 2) == 0.5, 0.5 == Fraction(1, 2), a > 1 / 3, a < 1 / 3, a == 1 / 3)
    nan = float("nan")
    print(a < math.inf, a > -math.inf, a < nan, a == nan, a != nan)
    top = 9223372036854775807
    near, further = Fraction(top, top - 1), Fraction(top - 1, top - 2)
    print(near < further, near > further, near == further)


def show_rounding() -> None:
    for f in (Fraction(7, 2), Fraction(5, 2), Fraction(-7, 2), Fraction(-1, 3), Fraction(4)):
        print(int(f), float(f), round(f), math.floor(f), math.ceil(f), math.trunc(f), round(f, 1), round(f, -1))
    print(round(Fraction(22, 7), 3), round(Fraction(12345), -2))


def show_containers() -> None:
    parts = [Fraction(1, 2), Fraction(1, 3), Fraction(3, 6), Fraction(2)]
    print(sum(parts, Fraction(0)), min(parts), max(parts), sorted(parts), parts.index(Fraction(1, 3)))
    start = Fraction(1, 6)
    print(sum((p * p for p in parts), start), sum((p for p in parts if p > 9), Fraction(0)), start)
    print(min(p - 1 for p in parts), max((p for p in parts if p > 9), default=start))
    print(len(set(parts)), Fraction(1, 2) in parts, Fraction(1, 2) in set(parts), min(Fraction(1), Fraction(1, 9)))
    print(hash(Fraction(2)) == hash(2), hash(Fraction(1, 2)), hash(Fraction(-1, 3)), hash(Fraction(-1)))
    names = {Fraction(1, 2): "half", Fraction(1, 4): "quarter"}
    names[Fraction(2, 4)] = "still half"
    print(names, names[Fraction(3, 12)])
    try:
        print(names[Fraction(1, 9)])
    except KeyError as error:
        print("missing", error)
    copied = copy.deepcopy(parts)
    copied[0] += 1
    print(parts[0], copied[0])


def scaled(value: int | Fraction, by: Fraction | int) -> Fraction:
    return Fraction(value) * by


class Quantity:  # noqa: PLW1641
    def __init__(self, value: Fraction | int) -> None:
        self.value: Fraction = Fraction(value)

    def __add__(self, other: "Quantity | int") -> "Quantity":
        if isinstance(other, int):
            return Quantity(self.value + other)
        return Quantity(self.value + other.value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Quantity) and self.value == other.value

    def __str__(self) -> str:
        return f"<{self.value}>"


def show_unions() -> None:
    print(scaled(3, Fraction(1, 6)), scaled(Fraction(1, 2), 4))
    print(Quantity(2) + Quantity(Fraction(1, 2)), Quantity(Fraction(1, 3)) + 1, Quantity(1) == Quantity(Fraction(2, 2)))
    mixed: list[int | Fraction] = [1, Fraction(1), Fraction(1, 2)]
    print(mixed, mixed[0] == mixed[1], mixed.count(1))
    rows = [[Fraction(i, j) for j in range(1, 4)] for i in range(2)]
    print(rows, all(all(cell >= 0 for cell in row) for row in rows))


def main() -> None:
    show_parsing()
    show_construction()
    show_operators()
    show_comparisons()
    show_rounding()
    show_containers()
    show_unions()


if __name__ == "__main__":
    main()
