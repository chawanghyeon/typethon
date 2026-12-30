from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class Ranking(Generic[T]):
    def __init__(self, items: list[T], score):
        self.scores: list[float] = [score(item) for item in items]


def main():
    r = Ranking(["a", "bb"], lambda s: len(s) / 2)
    print(r.scores)


if __name__ == "__main__":
    main()
