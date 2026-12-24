from typing import Self

from typethon import inout


class Tally:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self

    def __isub__(self: inout[Self], other: "Tally") -> Self:
        self.n -= other.n
        return self

    def __imul__(self, k: int) -> Self:
        self.n *= k
        return self


def grow(t: Tally) -> None:
    t += 1


def main() -> None:
    t = Tally(1)
    grow(t)
    t += "a"
    t -= t
    print(t.n)


if __name__ == "__main__":
    main()
