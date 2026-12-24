from dataclasses import dataclass
from typing import Protocol


class Measured(Protocol):
    size: int


@dataclass(frozen=True)
class Dot:
    size: int


def main() -> None:
    one: Measured = Dot(1)
    one.size = 2
    print(one.size)


if __name__ == "__main__":
    main()
