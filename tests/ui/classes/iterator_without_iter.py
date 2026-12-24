from typing import Self

from typethon import inout


class Ticket:
    def __init__(self) -> None:
        self.n: int = 0

    def __next__(self: inout[Self]) -> int:
        self.n += 1
        return self.n


class Loud(Ticket):
    def __next__(self: inout[Self]) -> int:
        self.n += 10
        return self.n


def take(t: inout[Ticket]) -> int:
    return next(t, 0)


def main() -> None:
    loud = Loud()
    print(next(loud), take(loud))
    for x in loud:
        print(x)


if __name__ == "__main__":
    main()
