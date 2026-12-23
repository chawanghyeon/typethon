from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Counter:
    count: int

    def bump(self: inout[Self], step: int) -> int:
        self.count += step
        return self.count

    def peek(self) -> int:
        return self.count

    @staticmethod
    def double(n: int) -> int:
        return n * 2


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> int:
        return 0


class Square(Shape):
    def __init__(self, side: int) -> None:
        super().__init__("square")
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


class Strip(Shape):
    def __init__(self, length: int) -> None:
        super().__init__("strip")
        self.length: int = length

    def area(self) -> int:
        return self.length * 2


class Ranker:
    def __init__(self, bonus: int) -> None:
        self.bonus: int = bonus

    def rank(self, word: str) -> int:
        return len(word) + self.bonus


def apply_all(f: Callable[[int], int], xs: list[int]) -> list[int]:
    return [f(x) for x in xs]


def apply_text(f: Callable[[str], str], s: str) -> str:
    return f(s)


def feed(f: Callable[[int], None]) -> None:
    f(1)
    f(2)


def lent_bound() -> None:
    c = Counter(0)
    totals = apply_all(c.bump, [1, 2, 3])
    print(totals, c.count)


def stored_bound() -> int:
    c = Counter(10)
    cb: Callable[[int], int] = c.bump
    return cb(1) + cb(2)


def table() -> list[int]:
    a = Counter(1)
    b = Counter(100)
    handlers: dict[str, Callable[[int], int]] = {"a": a.bump, "b": b.bump}
    return [handlers["a"](1), handlers["b"](1), handlers["a"](1)]


def unbound() -> list[int]:
    peek: Callable[[Counter], int] = Counter.peek
    double: Callable[[int], int] = Counter.double
    return [peek(Counter(4)), double(21)]


def text_methods(words: list[str]) -> list[str]:
    up: Callable[[str], str] = str.upper
    out = [up(w) for w in words]
    out.append(apply_text(str.lower, "MiXeD"))
    out.append(apply_text(str.strip, "  padded  "))
    return out


def builtins_as_values(words: list[str]) -> list[int]:
    size: Callable[[str], int] = len
    parse: Callable[[str], int] = int
    return [size(w) for w in words] + [parse("42")] + apply_all(abs, [-3, 4])


def make(kind: str, n: int) -> int:
    makers: dict[str, Callable[[int], Shape]] = {"square": Square, "strip": Strip}
    return makers[kind](n).area()


def push_into() -> list[int]:
    xs: list[int] = []
    feed(xs.append)
    return xs


def keys(words: list[str]) -> list[str]:
    ranker = Ranker(1)
    ordered = sorted(words, key=ranker.rank)
    longest = max(words, key=ranker.rank)
    ranks = list(map(ranker.rank, words))
    lowered = list(map(str.lower, ["AB", "Cd"]))
    return [*ordered, longest, str(ranks), str(lowered)]


def main() -> None:
    lent_bound()
    print(stored_bound(), table())
    print(unbound())
    print(text_methods(["ab", "Cd"]))
    print(builtins_as_values(["a", "bcd"]))
    print(make("square", 5), make("strip", 5))
    print(push_into())
    print(keys(["ccc", "a", "bb"]))


if __name__ == "__main__":
    main()
