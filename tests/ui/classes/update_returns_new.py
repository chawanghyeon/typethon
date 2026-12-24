from typing import Self

from typethon import inout


class Money:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self, k: int) -> "Money":
        return Money(self.n + k)


class Points:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, k: int) -> "Points":
        return Points(self.n + k)

    def __iadd__(self, k: int) -> "Points":
        return Points(self.n + k)

    def __ilshift__(self: inout[Self], k: int) -> "Points":
        return Points(self.n << k)


def main() -> None:
    m = Money(1)
    m += 2
    p = Points(1)
    p += 2
    print(m.n, p.n)


if __name__ == "__main__":
    main()
