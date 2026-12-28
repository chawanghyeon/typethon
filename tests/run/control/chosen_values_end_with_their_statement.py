from contextlib import closing
from dataclasses import dataclass


@dataclass
class Loud:
    name: str
    size: int

    def __del__(self) -> None:
        print("del", self.name)


@dataclass
class Box:
    item: Loud


class Door:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def close(self) -> None:
        print("closed", self.name)

    def __del__(self) -> None:
        print("del door", self.name)


def matched(first: bool) -> None:
    match Loud("left", 1) if first else Loud("right", 2):
        case Loud(name=x, size=1):
            print("one", x)
        case Loud(name=x):
            print("two", x)
    print("after the match")


def part_kept(first: bool) -> None:
    match Box(Loud("small", 1)) if first else Box(Loud("large", 2)):
        case Box(item=x):
            print("in the case", x.name)
    print("after the case")


def closed(front: bool) -> None:
    with closing(Door("front") if front else Door("back")):
        print("inside")
    print("after the door")


def failed(front: bool) -> None:
    try:
        with closing(Door("first") if front else Door("second")):
            raise ValueError("inside")
    except ValueError as e:
        print("caught", e)
    print("after the failure")


def main() -> None:
    for first in (True, False):
        matched(first)
        part_kept(first)
        closed(first)
        failed(first)
    print("end")


if __name__ == "__main__":
    main()
