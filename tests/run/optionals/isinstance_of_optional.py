from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: int


@dataclass
class Holder:
    note: str | None
    size: int | str | None
    shape: Shape | None


def text(value: str | None) -> str:
    if isinstance(value, str):
        return value.upper()
    return "nothing"


def early(value: int | None) -> int:
    if not isinstance(value, int):
        return -1
    return value + 1


def kind(value: int | str | None) -> str:
    if isinstance(value, int):
        return f"int {value + 1}"
    if isinstance(value, str):
        return f"str {value.upper()}"
    return "none"


def area(shape: Shape | None) -> int:
    if isinstance(shape, Circle):
        return shape.radius * shape.radius * 3
    return 0


def named(shape: Shape | None) -> str:
    return shape.name if isinstance(shape, Shape) else "no shape"


def held(h: Holder) -> str:
    parts = []
    if isinstance(h.note, str):
        parts.append(h.note + "!")
    if isinstance(h.size, int):
        parts.append(str(h.size * 2))
    if h.shape is not None and isinstance(h.shape, Circle):
        parts.append(f"radius {h.shape.radius}")
    return ",".join(parts)


def main() -> None:
    print(text("a"), text(None), early(3), early(None))
    print(kind(1), kind("x"), kind(None))
    circle = Circle("round", 2)
    print(area(circle), area(Shape("flat")), area(None))
    print(named(circle), named(None), named(Shape("flat")))
    print(held(Holder("hi", 4, Circle("c", 5))), held(Holder(None, "four", None)), held(Holder(None, None, circle)))
    given: list[str | None] = ["a", None, "b"]
    found = [v for v in given if isinstance(v, str)]
    print(found, isinstance(None if early(1) > 5 else "z", str))


if __name__ == "__main__":
    main()
