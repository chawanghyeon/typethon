from collections.abc import Iterator
from typing import Self

from typethon import inout, own


class Drain:
    def __init__(self, items: own[list[list[int]]]) -> None:
        self.items: list[list[int]] = items

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> list[int]:
        if not self.items:
            raise StopIteration
        return self.items.pop()


def numbers(limit: int) -> Iterator[int]:
    for i in range(limit):
        print("give", i)
        yield i


def loud(text: str) -> str:
    print("loud", text)
    return text.upper()


def main() -> None:
    names = ["a", "b", "c"]
    for name, n in zip((loud(x) for x in names if x != "b"), numbers(5)):
        print(name, n)
    for i, pair in enumerate(a + b for a in "xy" for b in "12" if a + b != "x2"):
        if i == 2:
            break
        print(i, pair)
    print([x for x in filter(lambda n: n > 1, filter(None, [0, 1, 2, 3]))])
    print(list(zip((x for x in names if x > "a"), (x for x in names if x < "c"))))
    print(list(enumerate(row for row in [[1], [], [2, 3]] if row)))
    print([list(zip((a * b for b in range(3) if b), names)) for a in range(3)])
    rows = Drain([[1], [2, 3]])
    for row in rows:
        row.append(0)
        print(row)
    print(next(rows, None))


if __name__ == "__main__":
    main()
