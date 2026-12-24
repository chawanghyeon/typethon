from collections.abc import Iterator, MutableMapping, Sequence
from typing import Self

from typethon import inout


class Headers(MutableMapping[str, float]):
    def __init__(self) -> None:
        self.held: dict[str, float] = {}

    def __getitem__(self, key: str) -> float:
        return self.held[key.lower()]

    def __setitem__(self: inout[Self], key: str, value: float) -> None:
        self.held[key.lower()] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        del self.held[key.lower()]

    def __iter__(self) -> Iterator[str]:
        return iter(self.held)

    def __len__(self) -> int:
        return len(self.held)


class Doubles(Sequence[int]):
    def __len__(self) -> int:
        return 3

    def __getitem__(self, at: int) -> int:  # type: ignore
        if at >= 3:
            raise IndexError("past the end")
        return at * 2


class Row:
    def __init__(self, cells: str) -> None:
        self.cells: list[str] = cells.split(",")

    def __reversed__(self) -> Iterator[str]:
        for cell in reversed(self.cells):
            yield cell + "!"


def main() -> None:
    a = Headers()
    a["X"] = 1.5
    a.update({"Y": 2.0, "z": 3.0})
    a.update([("q", 4.0)])
    print(dict(a), list(a.keys()), sorted(a), len(a), a.pop("Q"), a.pop("nope", 0.0), a.setdefault("w", 9.0))
    for name, value in a.items():
        print(name, value)
    print(a.popitem(), "X" in a, a == a, a.get("ZZ"))
    b = Doubles()
    print(b.index(4), b.count(2), list(b), 4 in b, list(reversed(b)), b[-1])
    print([cell for cell in reversed(Row("a,b").cells)])
    row = Row("a,b")
    for cell in reversed(row):
        print(cell)


if __name__ == "__main__":
    main()
