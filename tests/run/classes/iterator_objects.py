from typing import Self

from typethon import inout


class Countdown:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> int:
        if self.n <= 0:
            raise StopIteration
        self.n -= 1
        return self.n + 1


def main() -> None:
    for x in Countdown(3):
        print(x)
    print(list(Countdown(4)), sum(Countdown(4)), [x * 2 for x in Countdown(3) if x != 2])
    for i, x in enumerate(Countdown(2)):
        print(i, x)
    for letter, x in zip("ab", Countdown(5), strict=False):
        print(letter, x)
    c = Countdown(5)
    print(next(c))
    for x in c:
        if x == 3:
            break
    print(c.n, next(c), next(c, -1), next(c, -1), next(c, None))
    try:
        next(c)
    except StopIteration as e:
        print("stopped", repr(e), len(e.args))
    print(list(c), c.n)
    for x in Countdown(0):
        print("never", x)
    print("nothing")
    print(next(Countdown(7)), next(Countdown(0), 9))


if __name__ == "__main__":
    main()
