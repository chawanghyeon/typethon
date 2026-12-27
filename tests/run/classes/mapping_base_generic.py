from collections.abc import Iterator, Mapping
from typing import TypeVar

from typethon import borrow, own

K = TypeVar("K")
V = TypeVar("V")


class Table(Mapping[K, V]):
    def __init__(self, data: own[dict[K, V]]) -> None:
        self.data: dict[K, V] = data

    def __getitem__(self, key: K) -> borrow[V]:
        return self.data[key]

    def __iter__(self) -> Iterator[K]:
        yield from self.data

    def __len__(self) -> int:
        return len(self.data)


class Squares(Mapping[int, int]):
    def __init__(self, size: int) -> None:
        self.size: int = size

    def __getitem__(self, key: int) -> int:
        if key < 0 or key >= self.size:
            raise KeyError(key)
        return key * key

    def __iter__(self) -> Iterator[int]:
        yield from range(self.size)

    def __len__(self) -> int:
        return self.size

    def __contains__(self, key: int) -> bool:  # type: ignore
        print("asked", key)
        return 0 <= key < self.size


def main() -> None:
    names = Table({"a": 1, "b": 2})
    print(names["a"], names.get("c"), "b" in names, len(names))
    print([f"{k}={v}" for k, v in names.items()])
    print(names == Table({"b": 2, "a": 1}), names == Table({"a": 1}), names != Table({"a": 1, "b": 3}))
    words = Table({1: "x"})
    print(words.get(1), words.get(2, "none"), [v for v in words.values()])
    squares = Squares(4)
    print(3 in squares, 9 in squares, squares.get(3), squares.get(9, -1))
    print([k for k in squares.keys()], sum([v for v in squares.values()]))
    print(squares == Squares(4))
    try:
        print(squares[4])
    except KeyError as e:
        print("missing", e)
    if Squares(0):
        print("never")
    else:
        print("empty is false")


if __name__ == "__main__":
    main()
