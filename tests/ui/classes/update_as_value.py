from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self


def main() -> None:
    t = Tally()
    t.__iadd__(1)
    same = t.__iadd__(2)
    print(t.n, same)


if __name__ == "__main__":
    main()
