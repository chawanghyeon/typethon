from dataclasses import dataclass, is_dataclass


@dataclass
class Point:
    x: int


class Marked(Point):
    pass


class Shape:
    def area(self) -> int:
        return 0


@dataclass
class Square(Shape):
    side: int

    def area(self) -> int:
        return self.side * self.side


@dataclass
class Strip(Shape):
    length: int

    def area(self) -> int:
        return self.length


def point(x: int) -> Point:
    print("point", x)
    if x < 0:
        raise ValueError("negative")
    return Point(x)


def number(x: int) -> int:
    print("number", x)
    return x


def found(x: int) -> Point | None:
    print("found", x)
    return Point(x) if x > 0 else None


def maybe(p: Point | None) -> bool:
    return is_dataclass(p)


def shape(s: Shape) -> bool:
    return is_dataclass(s)


def maybe_shape(s: Shape | None) -> bool:
    return is_dataclass(s)


def either(v: Point | int) -> bool:
    return is_dataclass(v)


def main() -> None:
    print(is_dataclass(point(1)), is_dataclass(number(2)), is_dataclass(found(3)), is_dataclass(found(0)))
    try:
        print(is_dataclass(point(-1)))
    except ValueError as e:
        print("refused:", e)
    print(maybe(Point(1)), maybe(None))
    print(shape(Square(2)), shape(Strip(3)), shape(Shape()))
    print(maybe_shape(Square(2)), maybe_shape(Shape()), maybe_shape(None))
    print(either(Point(1)), either(3))
    print(is_dataclass(Marked(1)), is_dataclass(Marked), is_dataclass(Shape), is_dataclass("text"))


if __name__ == "__main__":
    main()
