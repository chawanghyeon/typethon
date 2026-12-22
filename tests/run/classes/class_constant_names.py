from dataclasses import dataclass
from enum import Enum
from typing import ClassVar


class Color(Enum):
    GREEN = 1


@dataclass
class Line:
    LIMIT: ClassVar[int] = 5
    GREEN = 1
    SIDE = 2

    def length(self) -> int:
        return self.LIMIT


@dataclass
class Dot:
    LIMIT2: int
    x: int = 0
    LIMIT3 = 2


@dataclass
class Spot:
    LIMIT3: int

    def SIDE(self) -> int:
        return 1


def main() -> None:
    print(Line().length(), Dot(1).x, Spot(1).LIMIT3, Spot(2).SIDE())


if __name__ == "__main__":
    main()
