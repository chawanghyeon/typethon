from typethon import inout
from typing import Self
from collections import Counter, defaultdict


class Tallies:
    def __init__(self) -> None:
        self.paths: defaultdict[int, Counter[int]] = defaultdict(Counter)
        self.grid: list[list[int]] = [[0, 0, 0], [0, 0, 0]]
        self.step: int = 0

    def tick(self: inout[Self]) -> int:
        self.step += 1
        return self.step

    def on_counters(self: inout[Self], way: int) -> None:
        self.paths[way][self.tick()] = 5

    def on_lists(self: inout[Self]) -> None:
        self.grid[0][self.tick()] = 5


def main() -> None:
    tallies = Tallies()
    tallies.on_counters(1)
    tallies.on_lists()
    print(tallies.paths[1][1], tallies.grid)


if __name__ == "__main__":
    main()
