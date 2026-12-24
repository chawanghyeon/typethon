from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Counter:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self: inout[Self], k: int) -> Self:
        if k < 0:
            print("skipped", k)
            return self
        self.n += k
        return self


class Box(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def __iadd__(self: inout[Self], item: own[T]) -> Self:
        self.items.append(item)
        return self


TOTAL = Counter(0)


def count(k: int) -> None:
    global TOTAL
    TOTAL += k


def grow(c: inout[Counter]) -> None:
    c += 7


def find(there: bool) -> Counter | None:
    return Counter(3) if there else None


def main() -> None:
    count(2)
    count(-1)
    count(3)
    print(TOTAL.n)
    c = Counter(1)
    grow(c)
    print(c.n)
    for there in (True, False):
        found = find(there)
        if found is not None:
            found += 1
            print(found.n)
        else:
            print("none")
    counters = [Counter(1), Counter(2)]
    for each in counters:
        each += 10  # noqa: PLW2901
    print([each.n for each in counters])
    numbers: Box[int] = Box()
    numbers += 4
    numbers += 5
    words: Box[str] = Box()
    words += "a"
    print(numbers.items, words.items)


if __name__ == "__main__":
    main()
