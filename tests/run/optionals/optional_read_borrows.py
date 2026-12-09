from dataclasses import dataclass


@dataclass
class Tree:
    label: str
    left: "Tree | None"


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: float


def count(t: Tree | None) -> int:
    if t is None:
        return 0
    return 1 + count(t.left)


def name_of(s: Shape | None) -> str:
    return "none" if s is None else s.name


def total(words: list[str] | None) -> int:
    return 0 if words is None else len(words)


def main() -> None:
    tree = Tree("a", Tree("b", None))
    print(count(tree), count(None), tree)
    c = Circle("disc", 1.0)
    shapes: list[Shape] = [Shape("sq"), Circle("o", 2.0)]
    print(name_of(c), name_of(shapes[1]), name_of(None), c)
    words = ["x", "y"]
    print(total(words), words)


if __name__ == "__main__":
    main()
