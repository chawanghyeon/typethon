from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Box:
    items: list[int]

    def add(self, n: int) -> None:
        self.items.append(n)


def push(row: list[int], n: int) -> None:
    row.append(n)


def keep(more: list[int]) -> Box:
    return Box(more)


def each(f: Callable[[list[int]], None], xs: list[int]) -> None:
    f(xs)


def main() -> None:
    box = keep([1])
    box.add(2)
    xs = [1]
    push(xs, 2)
    each(lambda given: given.append(3), xs)
    print(box, xs)


if __name__ == "__main__":
    main()
