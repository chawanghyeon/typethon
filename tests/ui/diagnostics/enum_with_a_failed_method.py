from enum import Enum
from typing import NamedTuple


class Kind(Enum):
    BAR = "####"

    def spots(self) -> Missing:  # noqa: F821
        return len(self.value)


class Point(NamedTuple):
    x: int

    def moved(self) -> Gone:  # noqa: F821
        return Point(self.x + 1)


def main() -> None:
    print(Kind.BAR.name, Point(1).x)
    left: int = "text"
    print(left)


if __name__ == "__main__":
    main()
