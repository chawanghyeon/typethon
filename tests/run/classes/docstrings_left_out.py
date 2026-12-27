from dataclasses import dataclass
from typing import NamedTuple


@dataclass
class Named:
    """A thing with a name."""

    name: str


class Point(NamedTuple):
    x: int
    y: int = 2


class Told(NamedTuple):
    """Two sides."""

    left: str


class Plain:
    pass


def main() -> None:
    print(Named.__doc__, Plain.__doc__, main.__doc__)
    print(Point.__doc__, Told.__doc__)
    print(Named("a"), Point(1), Told("b"))


if __name__ == "__main__":
    main()
