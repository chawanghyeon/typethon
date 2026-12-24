from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass


@dataclass
class Table:
    rows: Sequence[int]
    names: Mapping[str, Mapping[str, int]]


def made(rows: Sequence[int]) -> tuple[dict[str, int], Sequence[int]]:
    return {str(r): r for r in rows}, [r * 2 for r in rows]


def flat(rows: list[Iterable[int]]) -> int:
    return sum([sum(row) for row in rows])


def main() -> None:
    table = Table([1, 2], {"a": {"b": 1}})
    print(table.rows, table.names, made(table.rows), flat([[1], [2, 3]]))


if __name__ == "__main__":
    main()
