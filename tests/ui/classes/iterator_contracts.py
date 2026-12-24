from typing import Self

from typethon import inout


class Countdown:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> int:
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n


class Forgot:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iter__(self) -> Self:
        return self

    def __next__(self) -> int:
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n


def total(c: Countdown) -> int:
    found = 0
    for x in c:
        found += x
    return found


def main() -> None:
    c = Countdown(3)
    print(total(c), next(c, -1))
    print(list(Forgot(2)))


if __name__ == "__main__":
    main()
