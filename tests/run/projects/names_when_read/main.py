from typing import TYPE_CHECKING

import counter
from counter import bump, names

if TYPE_CHECKING:
    from shapes import Shape

names += ["main"]
level = 1


def step(n: int = level) -> int:
    return n


class Scale:
    def __init__(self, by: int = level) -> None:
        self.by: int = by

    def times(self, n: int = level * 10) -> int:
        return n * self.by


def louder() -> None:
    global level
    level += 1


def area(shape: "Shape | None") -> int:
    return 0 if shape is None else shape.side**2


def later() -> int:
    from counter import total

    return total


def main() -> None:
    bump()
    louder()
    print(counter.total, later(), names, counter.names)
    print(step(), level, Scale().by, Scale().times(), area(None))


if __name__ == "__main__":
    main()
