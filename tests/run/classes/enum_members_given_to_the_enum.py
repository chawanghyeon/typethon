from enum import Enum, IntEnum, StrEnum
from typing import Any


class Kind(Enum):
    A = "a"
    B = "b"


class Color(StrEnum):
    RED = "red"


class Level(IntEnum):
    LOW = 1


def shown(x: Kind | str | None) -> str:
    if isinstance(x, Kind):
        return x.value
    if x is None:
        return "-"
    return x.upper()


def two(x: Color | int | Level) -> str:
    if isinstance(x, (Color, Level)):
        return "enum " + x.name
    return str(x)


def every(x: Any) -> bool:  # noqa: ANN401
    return isinstance(x, str)


def colored(x: Color | str) -> Color:
    return Color(x)


def always(k: Kind) -> bool:
    return Kind(k) is k


def main() -> None:
    print(shown(Kind.A), shown("b"), shown(None))
    print(two(Color.RED), two(3))
    print(every("a"), colored("red"), colored(Color.RED), always(Kind.B))
    try:
        colored("blue")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
