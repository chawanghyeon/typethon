from typing import Self

from typethon import inout


class Meter:
    def __init__(self, start: int) -> None:
        self.total: int = start

    def add(self: inout[Self], v: float) -> None:
        self.total += v

    def reset(self: inout[Self]) -> int:
        total = 0
        self.total = 0
        return total


def summary(xs: list[float]) -> str:
    total = count = 0
    for x in xs:
        total += x
        count += 1
    return f"{count} items, {total} in all"


def main() -> None:
    print(summary([1.5, 2.25]), summary([0.5]))
    meter = Meter(2)
    meter.add(0.5)
    print(meter.total, meter.reset())
    meter.add(1.25)
    print(meter.total)


if __name__ == "__main__":
    main()
