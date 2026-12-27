from enum import Enum, Flag
from typing import NamedTuple


class Door:
    class State(Enum):
        OPEN = 1
        SHUT = 2

        def flipped(self) -> "Door.State":
            return Door.State.SHUT if self is Door.State.OPEN else Door.State.OPEN

        @property
        def label(self) -> str:
            return self.name.lower()

    class Frame:
        class Size(Enum):
            SMALL = (1, "small")
            LARGE = (9, "large")

            def __init__(self, width: int, text: str) -> None:
                self.width = width
                self.text = text

        def __init__(self, size: Size) -> None:
            self.size: Door.Frame.Size = size

    class Lock(Flag):
        KEY = 1
        CODE = 2

    class Spot(NamedTuple):
        x: int
        y: int

        def moved(self, by: int) -> "Door.Spot":
            return Door.Spot(self.x + by, self.y)

    def __init__(self) -> None:
        self.state: Door.State = Door.State.OPEN

    def told(self) -> str:
        return self.state.label + " then " + self.state.flipped().label

    def spot(self) -> str:
        return str(self.Spot(1, 2).moved(3))


def main() -> None:
    d = Door()
    print(d.told(), d.state, d.state.flipped(), d.spot())
    print([s.label for s in Door.State], len(Door.State), Door.State["OPEN"])
    frame = Door.Frame(Door.Frame.Size.LARGE)
    print(frame.size.width, frame.size.text)
    both = Door.Lock.KEY | Door.Lock.CODE
    print(Door.Lock.KEY in both, both.value)


if __name__ == "__main__":
    main()
