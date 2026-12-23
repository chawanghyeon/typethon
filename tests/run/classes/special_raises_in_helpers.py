from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


class Touchy:  # noqa: PLW1641
    def __init__(self, n: int, note: str) -> None:
        self.n: int = n
        self.note: str = note

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Touchy):
            return NotImplemented
        if self.n < 0 or other.n < 0:
            raise ValueError(f"eq {self.note} {other.note}")
        return self.n == other.n

    def __lt__(self, other: "Touchy") -> bool:
        if self.n < 0 or other.n < 0:
            raise ValueError("lt")
        return self.n < other.n

    def __repr__(self) -> str:
        if self.n > 100:
            raise RuntimeError("repr " + self.note)
        return f"T{self.n}"


@dataclass
class Pair(Generic[T]):
    first: T
    second: T

    def __len__(self) -> int:
        return 2

    def __str__(self) -> str:
        return f"<{self.first} | {self.second}>"


def made(ns: list[int]) -> list[Touchy]:
    return [Touchy(n, "note" + str(n)) for n in ns]


def main() -> None:
    xs = made([3, 1, -1, 2])
    for wanted in [1, 2]:
        try:
            print(xs.index(Touchy(wanted, "w")))
        except ValueError as e:
            print(e)
    try:
        xs.sort()
    except ValueError as e:
        print("sort", e, len(xs), sum(x.n for x in xs))
    try:
        print(made([1, -5]) == made([1, 2]))
    except ValueError as e:
        print(e)
    try:
        print({"a": made([1, 500, 3])})
    except RuntimeError as e:
        print("|", e)
    try:
        text = f"{made([2, 101])}" + "x"
        print(text)
    except RuntimeError as e:
        print(e)
    print(Pair(1, 2), len(Pair("a", "b")), f"{Pair('a', 'b')!s:>12}", [Pair("x", "y")])
    ys = made([5, 4, 9, 1])
    ys.sort(reverse=True)
    print(ys, Touchy(1, "a") in ys, Touchy(2, "a") not in ys, ys.count(Touchy(9, "")))
    ys.remove(Touchy(9, ""))
    print(ys, bool(Pair(1, 1)), not Pair(0, 0))


if __name__ == "__main__":
    main()
