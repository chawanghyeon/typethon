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


def main() -> None:
    c = Countdown(4)
    for x in c:
        print(x, c.n)


if __name__ == "__main__":
    main()
