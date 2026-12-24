from dataclasses import dataclass


@dataclass
class Point:
    x: int
    on: bool = False


def kind(value: int | str | bool | float) -> str:
    return type(value).__name__


def named(value: int | list[int] | None) -> str:
    if value is None:
        return "none"
    return "one" if isinstance(value, int) else f"{len(value)} of them"


def passed(n: int, half: float, on: bool) -> None:
    print(kind(n), kind(half), kind(on), kind(n + 1), named(n), named([n]), named(None))


def main() -> None:
    passed(1, 0.5, True)
    points = [Point(3), Point(4, True)]
    counts = {"a": 7}
    for index, point in enumerate(points):
        print(kind(index), kind(point.x), kind(point.on), named(point.x), kind(counts["a"]), named(points[0].x))


if __name__ == "__main__":
    main()
