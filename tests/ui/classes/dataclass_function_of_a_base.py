from dataclasses import astuple, dataclass, fields, replace


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: int = 1


def names(shape: Shape) -> list[str]:
    return [f.name for f in fields(shape)]


def renamed(shape: Shape) -> str:
    return repr(replace(shape, name="new"))


def parts(shape: Shape) -> str:
    return str(astuple(shape))


def main() -> None:
    print(names(Circle("c", 4)), renamed(Circle("c", 4)), parts(Circle("c", 4)))


if __name__ == "__main__":
    main()
