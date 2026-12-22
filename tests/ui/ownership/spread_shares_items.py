from dataclasses import dataclass


@dataclass
class Point:
    x: int


def lists(rows: list[list[int]]) -> list[list[int]]:
    return [*rows, [3]]


def objects(ps: list[Point]) -> list[Point]:
    return [Point(0), *ps]


def entries(table: dict[str, list[int]]) -> dict[str, list[int]]:
    return {"k": [0], **table}


def values(table: dict[str, list[int]]) -> list[list[int]]:
    return [*table.values()]


def unpacked(rows: list[list[int]]) -> list[list[int]]:
    first, *rest = rows
    return rest + [first]


def main() -> None:
    print(lists([[1]]), objects([Point(1)]), entries({"a": [1]}), values({"b": [2]}), unpacked([[1], [2]]))


if __name__ == "__main__":
    main()
