from dataclasses import dataclass
from decimal import Decimal
from typing import TypeAlias

Scalar: TypeAlias = int | float | str | bool | None


@dataclass
class Reading:
    name: str
    value: int | float


def total(numbers: list[int | float]) -> int | float:
    whole, real, exact = 0, 0.0, True
    for number in numbers:
        if isinstance(number, int):
            whole += number
        else:
            real += number
            exact = False
    if exact:
        return whole
    return whole + real


def summary(numbers: list[int | float]) -> int | float | dict[str, int]:
    if len(numbers) == 0:
        return {"empty": 0}
    return total(numbers)


def report(kind: str, numbers: list[int | float]) -> int | float | str | None:
    if kind == "sum":
        return total(numbers)
    return None


def as_float(value: Scalar) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return -1.0
    return float(value)


def identity(value: Scalar) -> int | str:
    if isinstance(value, bool) or not isinstance(value, int | str):
        return "none"
    return value


def kind(value: Scalar) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return f"bool {not value}"
    if isinstance(value, int):
        return f"int {value + 1}"
    if isinstance(value, float):
        return f"float {value / 2}"
    return f"str {value.upper()}"


def matched(value: int | float | bool) -> str:
    match value:
        case bool(flag):
            return f"flag {flag}"
        case 1:
            return "one"
        case int(n):
            return f"int {n}"
        case float(x):
            return f"float {x}"


def whole(value: int | bool) -> str:
    return f"{isinstance(value, int)} {isinstance(value, bool)} {int(value)}"


def same(a: int | float, b: int | float) -> str:
    return f"{a} {b} {a == b} {a != b} {a == 1} {b == 1.0} {[a] == [b]} {(a, 2) == (b, 2)}"


def flags(a: int | bool, b: int | bool) -> bool:
    return a == b


def priced(a: int | Decimal, b: int | Decimal) -> bool:
    return a == b


def main() -> None:
    numbers: list[int | float] = [1, 2.5, 3]
    print(numbers, total(numbers), total([1, 2]), summary([]), summary([1, 2.0]), report("sum", numbers))
    values: list[Scalar] = [1, 1.0, True, 2.5, "x", None]
    for value in values:
        print(kind(value), as_float(value), identity(value), type(value).__name__)
    print(values)
    print(same(1, 1.0), same(1.0, 1), same(2, 2.5))
    print(same(2**53 + 1, 2.0**53), same(2**53, 2.0**53), same(9223372036854775807, 2.0**63), same(float("nan"), 1))
    print(flags(True, 1), flags(0, False), flags(2, True), whole(True), whole(3))
    print(priced(3, Decimal("3.0")), priced(Decimal("3.5"), 3))
    print(matched(True), matched(1), matched(1.0), matched(4), matched(4.5))
    print(Reading("a", 1) == Reading("a", 1.0), Reading("b", 2.5))


if __name__ == "__main__":
    main()
