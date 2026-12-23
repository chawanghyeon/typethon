from enum import Enum, IntEnum


class Level(IntEnum):
    """How loud a message is."""

    LOW = 1
    HIGH = 2
    TOP = HIGH


class Shape(Enum):
    """A shape with a method."""

    SQUARE = "square"
    LINE = "line"

    def closed(self) -> bool:
        return self is Shape.SQUARE


def main() -> None:
    print(Level.TOP, list(Level), len(Shape))
    for shape in Shape:
        print(shape, shape.value, shape.closed())


if __name__ == "__main__":
    main()
