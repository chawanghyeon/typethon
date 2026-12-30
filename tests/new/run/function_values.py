from collections.abc import Callable
from typing import TypeVar

from typethon import inout, own


def twice(x: int) -> int:
    return 2 * x


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


T = TypeVar("T")
U = TypeVar("U")


def mapped(f: Callable[[T], U], xs: list[T]) -> list[U]:
    return [f(x) for x in xs]


def maker(n: int) -> Callable[[int], int]:
    return lambda x: x + n


def counter() -> Callable[[], int]:
    n = 0

    def step() -> int:
        nonlocal n
        n += 1
        return n

    return step


class Button:
    def __init__(self, on: own[Callable[[str], None]]) -> None:
        self.on: Callable[[str], None] = on

    def press(self) -> None:
        self.on("pressed")


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self: inout["Log"], line: str) -> None:
        self.lines.append(line)


def each(xs: list[int], f: Callable[[int], None]) -> None:
    for x in xs:
        f(x)


def main() -> None:
    print(apply(twice, 4), apply(lambda x: x * x, 5), apply(abs, -3))
    print(mapped(lambda s: len(s), ["a", "bcd"]), mapped(str, [1, 2]), mapped(str.upper, ["x", "y"]))
    add = maker(10)
    print(add(1), add(2))
    c = counter()
    c()
    c()
    print(c())
    total = 0
    seen: list[int] = []

    def see(x: int) -> None:
        nonlocal total
        total += x
        seen.append(x)

    see(1)
    each([1, 2, 3], see)
    print(total, seen)

    def fact(n: int) -> int:
        return 1 if n < 2 else n * fact(n - 1)

    print(fact(6))
    Button(lambda s: print("got", s)).press()
    log = Log()
    each([7, 8], lambda x: log.add(str(x)))
    print(log.lines)
    table: dict[str, Callable[[int], int]] = {"twice": twice, "neg": lambda x: -x}
    for name, f in table.items():
        print(name, f(3))
    print(table["neg"](9))
    n = 1

    def bump() -> int:
        nonlocal n
        n += 10
        return n

    n += bump()
    print(n, n + bump(), n)
    print(sorted(["bb", "a"], key=len), max([3, 1], key=lambda x: -x))


if __name__ == "__main__":
    main()
