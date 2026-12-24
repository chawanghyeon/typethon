from typing import Self

from typethon import inout


class Base:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self

    def shown(self) -> str:
        return f"base {self.n}"


class Loud(Base):
    def __iadd__(self: inout[Self], k: int) -> Self:
        print("loud", k)
        super().__iadd__(k * 2)
        return self

    def shown(self) -> str:
        return f"loud {self.n}"


class Quiet(Base):
    def shown(self) -> str:
        return f"quiet {self.n}"


def main() -> None:
    loud = Loud(1)
    loud += 2
    quiet = Quiet(1)
    quiet += 2
    print(loud.shown(), quiet.shown())
    items: list[Base] = [Base(10), Loud(20), Quiet(30)]
    for i in range(len(items)):
        items[i] += i + 1
    print([item.shown() for item in items])


if __name__ == "__main__":
    main()
