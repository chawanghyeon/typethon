from typing import Self

from typethon import inout


class Meter:
    high: float

    def __init__(self) -> None:
        self.high, self.seen = 0, 0

    def add(self: inout[Self], v: float) -> None:
        self.high += v
        self.seen += 1


def spread(xs: list[float]) -> str:
    total = squares = count = 0
    for x in xs:
        total += x
        squares += x * x
        count += 1
    return f"{count} {total} {squares}"


def main() -> None:
    print(spread([1.5, 2.5, 4.0]))
    meter = Meter()
    meter.add(0.5)
    print(meter.high, meter.seen)


if __name__ == "__main__":
    main()
