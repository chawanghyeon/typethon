from collections.abc import Callable

from typethon import own


def tally(values: list[int]) -> tuple[int, int]:
    count = 0
    total = 0

    def add(x: int) -> None:
        nonlocal count, total
        count += 1
        total += x

    for v in values:
        add(v)
    return count, total


def log_lines(words: list[str]) -> str:
    text = ""

    def push(word: str) -> None:
        nonlocal text
        text = text + word + ";"

    for w in words:
        push(w)
    push("end")
    return text


def collect(words: list[str]) -> list[str]:
    seen: list[str] = []

    def note(word: str) -> None:
        if word not in seen:
            seen.append(word)

    for w in words:
        note(w)
    return seen


def levels() -> int:
    n = 0

    def outer() -> None:
        def inner() -> None:
            nonlocal n
            n += 10

        inner()
        inner()

    outer()
    n += 1
    return n


def reset() -> int:
    n = 5

    def zero() -> None:
        nonlocal n
        n = 0

    zero()
    n += 2
    return n


def swap_in(first: str) -> list[str]:
    current: list[str] = [first]

    def replace(more: own[list[str]]) -> None:
        nonlocal current
        current = more

    replace(["x", "y"])
    return current


def apply_twice(f: Callable[[], None]) -> None:
    f()
    f()


def lent() -> int:
    n = 1

    def bump() -> None:
        nonlocal n
        n += 5

    apply_twice(bump)
    apply_twice(lambda: bump())  # noqa: PLW0108
    return n


def counter(start: int) -> Callable[[], int]:
    n = start

    def tick() -> int:
        nonlocal n
        n += 1
        return n

    return tick


def memo() -> Callable[[int], int]:
    cache: dict[int, int] = {}

    def square(x: int) -> int:
        if x not in cache:
            cache[x] = x * x
        return cache[x]

    return square


def collector(first: str) -> Callable[[str], str]:
    parts: list[str] = [first]

    def add(word: str) -> str:
        parts.append(word)
        return ",".join(parts)

    return add


def running(start: int) -> Callable[[int], int]:
    acc = start

    def step(x: int) -> int:
        nonlocal acc
        acc = acc + x
        return acc

    return step


def late(step: int) -> Callable[[], int]:
    base = step

    def get() -> int:
        return base

    base = base + 1
    return get


def main() -> None:
    print(tally([3, 4, 5]))
    print(log_lines(["a", "b"]))
    print(collect(["x", "y", "x", "z", "y"]))
    print(levels(), reset(), swap_in("q"), lent())
    a = counter(10)
    b = counter(20)
    print(a(), a(), b(), a())
    sq = memo()
    print(sq(3), sq(3), sq(4))
    c = collector("first")
    print(c("one"), c("two"))
    f = running(0)
    print(f(1), f(2))
    g = running(100)
    print(g(1), g(1))
    print(late(4)())


if __name__ == "__main__":
    main()
