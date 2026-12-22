from typing import TypedDict


class Point(TypedDict):
    x: int
    y: int


def total(values: dict[str, int]) -> int:
    return sum(values.values())


def main() -> None:
    p: Point = {"x": 1, "y": 2}
    print(total(p))


if __name__ == "__main__":
    main()
