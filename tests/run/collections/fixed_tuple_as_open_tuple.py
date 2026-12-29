from dataclasses import dataclass, field
from typing import NamedTuple


class Pair(NamedTuple):
    a: str
    b: str


@dataclass
class Table:
    header: tuple[str, ...]
    rows: list[tuple[int, ...]] = field(default_factory=list)
    extra: tuple[float, ...] | None = None


def size(row: tuple[str, ...], more: tuple[str, ...] | None = None) -> int:
    return len(row) + len(more or ())


def made(n: int) -> tuple[str, str]:
    return ("x" * n, "y" * n)


def longest(a: str, b: str) -> tuple[str, ...]:
    pair = (a, b)
    return pair


def main() -> None:
    row = ("a", "b", "c", "d")
    print(size(row), size(("x", "y")), size(made(3)), size(made(1), row))
    rows: list[tuple[str, ...]] = [row, ("q",)]
    print(rows, longest("k", "l"))
    header: tuple[str, ...] = row
    print(header[1:], row)
    point = (1, 2)
    table = Table(made(2), extra=(0.5, 1.5))
    table.rows.append(point)
    table.rows += [point]
    table.header = row
    print(table, point)
    by: dict[str, tuple[int, ...]] = {"p": point}
    by["q"] = point
    print(by)
    print(Pair("m", "n"))


if __name__ == "__main__":
    main()
