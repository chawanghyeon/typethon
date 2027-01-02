from collections.abc import Iterable, Iterator
from typing import Self, TypeVar

from typethon import inout

T = TypeVar("T")


def count() -> Iterator[int]:
    n = 0
    while True:
        print("made", n)
        yield n
        n += 1


def first(xs: Iterable[int], k: int) -> list[int]:
    out: list[int] = []
    for x in xs:
        if len(out) == k:
            break
        out.append(x)
    return out


def doubled(xs: Iterable[int]) -> Iterator[int]:
    for x in xs:
        print("double", x)
        yield x * 2


def pick(xs: Iterable[T]) -> T | None:
    for x in xs:
        return x
    return None


def show(xs: Iterable[int | str]) -> None:
    for x in xs:
        print("show", x)


def mean(xs: Iterable[float]) -> float:
    total = 0.0
    n = 0
    for x in xs:
        total += x
        n += 1
    return total / n


class Box:
    def __init__(self, xs: Iterable[str]) -> None:
        self.held: list[str] = list(xs)

    def add(self: inout[Self], xs: Iterable[str], *, twice: bool = False) -> int:
        for x in xs:
            self.held.append(x)
            if twice:
                self.held.append(x)
        return len(self.held)


def main() -> None:
    print(first(count(), 3))
    print(first([1, 2, 3, 4], 2), first(range(10), 4), first((5, 6), 9))
    for y in doubled(x for x in [1, 2, 3] if x != 2):
        print("got", y)
    print(list(doubled(doubled(map(abs, [-1, -2])))))
    print(pick(c for c in "xyz"), pick(zip([1], "a")), pick([3.5]))
    print(mean(x / 2 for x in range(4)), mean(float(x) for x in enumerate_len("abc")))
    box = Box(w.upper() for w in ["a", "b"])
    print(box.add((w for w in ["c"]), twice=True), box.add(xs=reversed(["d", "e"])), box.held)
    show(x for x in [1, 2])
    show(map(str, [1]))
    pairs = [first((a * b for a in range(3) for b in range(1, 3)), n) for n in range(3)]
    print(pairs)


def enumerate_len(text: str) -> Iterator[int]:
    for i, _ in enumerate(text):
        yield i


if __name__ == "__main__":
    main()
