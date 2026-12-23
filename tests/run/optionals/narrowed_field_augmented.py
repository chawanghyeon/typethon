from typing import Self

from typethon import inout


class C:
    def __init__(self) -> None:
        self.n: int | None = 1

    def up(self: inout[Self]) -> None:
        if self.n is not None:
            self.n += 1


def main() -> None:
    c = C()
    c.up()
    print(c.n)
    k: int | None = 2 if c.n is None else 5
    if k is not None:
        k += 1
        print(k)


if __name__ == "__main__":
    main()
