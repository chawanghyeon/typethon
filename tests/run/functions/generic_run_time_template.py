from dataclasses import dataclass
from enum import Enum
from typing import TypeVar

T = TypeVar("T")


class Mode(Enum):
    FAST = "fast"


@dataclass
class Point:
    x: int


def percent(value: T, template: str) -> str:
    return template % value


def formatted(value: T, template: str) -> str:
    return template.format(value)


def main() -> None:
    print(percent(3, "[%4d]"), percent("a", "[%-4s]"), percent(Mode.FAST, "%s"), percent(Point(1), "%r"))
    print(formatted(3, "{:>4}"), formatted("a", "{:-^5}"), formatted(Mode.FAST, "{}"), formatted(Point(1), "{!r}"))


if __name__ == "__main__":
    main()
