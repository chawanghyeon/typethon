from collections.abc import Iterator
from typing import Self

from typethon import inout

SEEN = 0


class Tickets:
    def __init__(self) -> None:
        self.n: int = 0

    def take(self: inout[Self]) -> int:
        self.n += 1
        return self.n

    def named(self: inout[Self], name: str) -> str:
        self.n += 1
        return f"{name}{self.n}"


def counting(n: int) -> Iterator[int]:
    global SEEN
    for i in range(n):
        SEEN += 100
        yield i
    SEEN += 1000


def spare(name: str) -> list[str]:
    print("spare", name)
    return [name]


def numbers(name: str) -> list[int]:
    print("numbers", name)
    return [1, 2]


def rows(n: int) -> Iterator[list[str]]:
    for i in range(n):
        yield [str(i)]


def main() -> None:
    tickets = Tickets()
    it = iter([10, 20, 30])
    print(next(it, tickets.take()), tickets.n)
    print(next((x for x in [5, 6] if x > 5), tickets.take()), tickets.n)
    print(next((x for x in [5, 6] if x > 6), tickets.take()), tickets.n)
    next(it, tickets.take())
    print(tickets.n)
    try:
        print(next(it, int("none")))
    except ValueError:
        print("the default failed")
    print(next(it), next(it, tickets.take()), tickets.n)
    words = iter(["a"])
    print(next(words, tickets.named("w")), next(words, tickets.named("w")))
    lists = rows(1)
    print(next(lists, spare("x")), next(lists, spare("y")))
    kept = "kept"
    print(next(words, kept), kept)
    print(next((n for n in numbers("a") if n > 1), len(spare("b"))))
    print(next((n for n in numbers("c") if n > 2), len(spare("d"))))
    none = counting(0)
    print(next(none, SEEN), SEEN)


if __name__ == "__main__":
    main()
