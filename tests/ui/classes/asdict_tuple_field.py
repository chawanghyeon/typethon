from dataclasses import asdict, dataclass
from typing import NamedTuple


@dataclass
class Point:
    xy: tuple[int, int]


class Pin(NamedTuple):
    label: str
    at: Point


@dataclass
class Map:
    pin: Pin


def main() -> None:
    print(asdict(Point((1, 2))))
    print(asdict(Map(Pin("a", Point((1, 2))))))


if __name__ == "__main__":
    main()
