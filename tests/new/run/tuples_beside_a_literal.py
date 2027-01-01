from typing import Literal


def mode(kind: Literal["a", "b"]) -> str:
    return kind


def both(value: int | tuple[int, int] | str) -> str:
    return str(value)


def main() -> None:
    cells: set[int | tuple[int, int]] = {5, (1, 2), 3, (0, 0), 40}
    found: list[tuple[int, str] | None] = [(1, "a"), None]
    print(mode("a"), len(cells), (1, 2) in cells, found, both((1, 2)))
    last: tuple[int, int] | None = (1, 2)
    print(last)


if __name__ == "__main__":
    main()
