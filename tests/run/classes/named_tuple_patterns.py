from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int


def show(v: Point | str) -> str:
    if isinstance(v, Point):
        return f"{v.x}"
    return v


def main() -> None:
    p: Point | None = Point(1, 2)
    if p is not None:
        print(p.y)
    print(show(Point(3, 4)), show("s"))
    match Point(5, 6):
        case Point(x=5, y=y):
            print(y)
        case _:
            print("no")


if __name__ == "__main__":
    main()
