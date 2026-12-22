from enum import Enum, IntEnum, StrEnum


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Tag(str, Enum):  # noqa: UP042
    A = "a"
    B = "b"


class Size(int, Enum):
    SMALL = 10
    LARGE = 20


def shout(s: str) -> str:
    return s.upper()


def double(n: int) -> int:
    return n * 2


def label(c: Color) -> str:
    return c


def main() -> None:
    print(Color.RED, str(Color.BLUE), f"{Color.RED}", repr(Color.RED))
    print(Level.HIGH, f"{Level.LOW}", repr(Level.HIGH), double(Level.HIGH))
    print(Tag.A, f"{Tag.B}", repr(Tag.A), Tag.A.value, Size.SMALL, double(Size.LARGE.value))
    print(shout(Color.RED), shout(Tag.B.value), Color.RED == "red", Tag.A == "a", Level.LOW == 1, label(Color.BLUE))
    names: dict[str, int] = {"red": 1}
    print(names[Color.RED], Color("blue"), Level(2), Tag("a"), Size(20))
    print([c.name for c in Color], Color.RED.value, "blue" == Color.BLUE)


if __name__ == "__main__":
    main()
