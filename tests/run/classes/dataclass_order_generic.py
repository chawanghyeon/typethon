from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeVar


@dataclass
class Level:
    rank: int

    def __lt__(self, other: Level) -> bool:
        return self.rank < other.rank

    def __le__(self, other: Level) -> bool:
        return self.rank <= other.rank + 1


T = TypeVar("T")
L = TypeVar("L", bound=Level)


@dataclass(order=True)
class Entry(Generic[T]):
    rank: int
    label: str
    held: T = field(compare=False)


@dataclass(order=True)
class Task(Generic[L]):
    level: L
    title: str


def main() -> None:
    one, two = Entry(1, "b", [1, 2]), Entry(1, "c", [3])
    print(one < two, one <= two, one > two, one >= two, one == Entry(1, "b", [4]))
    print(Entry(2, "a", "x") < Entry(1, "z", "y"), Entry(1, "a", 0.5) >= Entry(1, "a", 1.5))
    entries = [Entry(3, "z", 1), Entry(2, "y", 2), Entry(2, "x", 3)]
    entries.sort()
    print([e.label for e in entries])
    low, high = Task(Level(1), "x"), Task(Level(2), "a")
    print(low < high, low <= high, high <= low, high < low, low <= Task(Level(1), "w"))


if __name__ == "__main__":
    main()
