from dataclasses import astuple, dataclass, fields, is_dataclass, replace


@dataclass
class Shape:
    name: str

    def names(self) -> list[str]:
        return [f.name for f in fields(self)]

    def renamed(self) -> str:
        return repr(replace(self, name="new"))

    def parts(self) -> str:
        return str(astuple(self))


@dataclass
class Circle(Shape):
    radius: int = 1


@dataclass
class Tag:
    word: str


@dataclass
class LongTag(Tag):
    size: int = 1


def marked(tag: Tag) -> str:
    return f"{replace(tag, word='m')} {astuple(tag)} {[f.name for f in fields(tag)]}"


def described(shape: Shape) -> str:
    return f"{shape.names()} {shape.renamed()} {shape.parts()} {is_dataclass(shape)}"


def main() -> None:
    shapes: list[Shape] = [Shape("s"), Circle("c", 4)]
    for shape in shapes:
        print(described(shape))
    print(marked(Tag("a")), LongTag("b", 2))
    exact = Shape("e")
    print(replace(exact, name="f"), astuple(exact), [f.name for f in fields(exact)])


if __name__ == "__main__":
    main()
