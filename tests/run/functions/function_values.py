from collections.abc import Callable, Iterator
from dataclasses import dataclass


def twice(f: Callable[[int], int], x: int) -> int:
    return f(f(x))


def inc(n: int) -> int:
    return n + 1


def apply_all(f: Callable[[int], int], xs: list[int]) -> list[int]:
    return [f(x) for x in xs]


def passed_on(f: Callable[[int], int], x: int) -> int:
    return twice(f, x) + apply_all(f, [x])[0]


def labelled(name: Callable[[int], str], count: int) -> list[str]:
    out = []
    for i in range(count):
        out.append(name(i))
    return out


def mapped(f: Callable[[int], int], xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield f(x)


def checked(f: Callable[[int], int], x: int) -> int:
    try:
        return f(x)
    except ValueError as e:
        print("caught", e)
        return -1


@dataclass
class Counter:
    step: int

    def scaled(self, xs: list[int]) -> list[int]:
        def by_step(n: int) -> int:
            return n * self.step

        return apply_all(by_step, xs)


def captures() -> None:
    step = 3
    words = ["a", "bb"]

    def add(n: int) -> int:
        return n + step

    def width(n: int) -> int:
        return len(words[n % len(words)]) + add(n)

    print(twice(inc, 1), twice(add, 1), add(10), width(1))
    print(apply_all(width, [0, 1, 2]), passed_on(add, 2))
    step = 10
    print(add(1), twice(lambda n: n * step, 2))
    prefix = "item"
    print(labelled(lambda i: f"{prefix}-{i}", 3))


def late() -> None:
    def show(n: int) -> None:
        print(n + later)

    later = 1
    show(1)
    later = 5
    show(1)


def recursion() -> None:
    limit = 3

    def count(n: int) -> int:
        return 0 if n >= limit else 1 + count(n + 1)

    def even(n: int) -> bool:
        return True if n == 0 else odd(n - 1)

    def odd(n: int) -> bool:
        return False if n == 0 else even(n - 1)

    print(count(0), even(4), odd(4), even(limit))


def nesting() -> None:
    base = 100

    def outer(n: int) -> int:
        offset = 10

        def inner(m: int) -> int:
            return m + offset + base

        return twice(inner, n)

    print(outer(1), [twice(lambda y: y + base, x) for x in range(3)])


def generators() -> None:
    factor = 2

    def doubled(xs: list[int]) -> Iterator[int]:
        for x in xs:
            yield x * factor

    print(list(doubled([1, 2])), list(mapped(lambda v: v - factor, [5, 6])))
    numbers = [3, 1, 2]

    def key(n: int) -> int:
        return -n * factor

    print(sorted(numbers, key=key), max(numbers, key=key))


def failing(n: int) -> int:
    if n < 0:
        raise ValueError("negative")
    return n


def main() -> None:
    captures()
    late()
    recursion()
    nesting()
    generators()
    print(Counter(4).scaled([1, 2]))
    print(checked(failing, 5), checked(failing, -5))


if __name__ == "__main__":
    main()
