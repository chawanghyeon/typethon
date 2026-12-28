from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Level:
    rank: int

    def __lt__(self, other: Level) -> bool:
        return self.rank < other.rank

    def __le__(self, other: Level) -> bool:
        return self.rank <= other.rank + 1


@dataclass
class Plain:
    rank: int

    def __lt__(self, other: Plain) -> bool:
        return self.rank < other.rank


@dataclass(order=True)
class Task:
    level: Level
    title: str


@dataclass(order=True)
class Nested:
    task: Task
    plain: Plain


def main() -> None:
    low, high = Task(Level(1), "x"), Task(Level(2), "a")
    print(low < high, low <= high, high <= low, high < low)
    print(low >= high, low > high)
    print(low <= Task(Level(1), "w"), low < Task(Level(1), "y"), low <= Task(Level(1), "x"))
    one = Nested(Task(Level(2), "a"), Plain(1))
    print(one <= Nested(Task(Level(1), "a"), Plain(1)), one <= Nested(Task(Level(4), "a"), Plain(0)))
    print(one < Nested(Task(Level(2), "a"), Plain(2)), one <= Nested(Task(Level(2), "a"), Plain(1)))


if __name__ == "__main__":
    main()
