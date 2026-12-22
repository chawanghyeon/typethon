from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: int


@dataclass
class Ring(Circle):
    inner: int


@dataclass
class Square(Shape):
    side: int


@dataclass
class Box(Generic[T]):
    item: T


class Failure(ValueError):
    pass


class Deep(Failure):
    pass


def make(n: int) -> Shape:
    if n == 0:
        return Circle("c", 1)
    if n == 1:
        return Ring("r", 2, 1)
    if n == 2:
        return Square("s", 3)
    return Shape("plain")


def count() -> int:
    print("evaluated")
    return 4


def label(x: int | str | list[int] | None) -> str:
    return type(x).__name__


def main() -> None:
    print(type(3).__name__, type(2.5).__name__, type(True).__name__, type("a").__name__)  # noqa: UP003
    print(type(None).__name__, type([1]).__name__, type({1: 2}).__name__, type((1, 2)).__name__)
    print(type({1}).__name__, type(Circle("c", 1)).__name__)
    print(type(count()).__name__)
    print(type(count() + 1).__name__)
    for i in range(4):
        s = make(i)
        print(type(s).__name__, f"{s}")
    shapes = [make(0), make(1), make(2)]
    for sh in shapes:
        print(type(sh).__name__)
    print(type(shapes).__name__, type(shapes[1]).__name__)
    print(label(1), label("x"), label([1]), label(None))
    maybe: Shape | None = make(1)
    print(type(maybe).__name__)
    maybe = None
    print(type(maybe).__name__)
    pair: Circle | Square | int = Square("q", 1)
    print(type(pair).__name__)
    pair = Ring("z", 1, 1)
    print(type(pair).__name__)
    b = Box(3)
    print(type(b).__name__)
    for text in ["x", "7", ""]:
        try:
            if text == "":
                raise Deep("deep")
            if text == "x":
                raise Failure("f")
            print(int(text) // (int(text) - 7))
        except Exception as e:
            print(type(e).__name__, e)
    try:
        print([1][3])
    except LookupError as e:
        print(type(e).__name__)
    try:
        print({"a": 1}["b"])
    except Exception as err:
        print(type(err).__name__, "|", f"{type(err).__name__}: {err}")


if __name__ == "__main__":
    main()
