from typing import Self

from typethon import own


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: own[Self], k: int) -> Self:
        self.n += k
        return self


def main() -> None:
    t = Tally()
    t += 2
    print(t.n)


if __name__ == "__main__":
    main()
