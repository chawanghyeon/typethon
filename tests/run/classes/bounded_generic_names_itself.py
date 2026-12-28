from __future__ import annotations

from typing import Generic, TypeVar

from typethon import own


class Level:
    def __init__(self, rank: int) -> None:
        self.rank: int = rank


L = TypeVar("L", bound=Level)


class Task(Generic[L]):
    def __init__(self, level: own[L]) -> None:
        self.level: L = level

    def above(self, other: Task[L]) -> bool:
        return self.level.rank > other.level.rank


def main() -> None:
    print(Task(Level(1)).above(Task(Level(2))))


if __name__ == "__main__":
    main()
