from typing import Self

from typethon import inout


class Base:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self


class Twice(Base):
    def __iadd__(self: inout[Self], k: int) -> Self:
        return super().__iadd__(k * 2)


def main() -> None:
    t = Twice()
    t += 2
    print(t.n)


if __name__ == "__main__":
    main()
