from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        if k > 0:
            self.n += k
            return self

    def __isub__(self: inout[Self], k: int) -> Self:
        if k == 0:
            return
        self.n -= k
        return self


def main() -> None:
    t = Tally()
    t += 2
    t -= 1
    print(t.n)


if __name__ == "__main__":
    main()
