from typing import Self

from typethon import borrow, inout, own


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self


class Shelf:
    def __init__(self) -> None:
        self.held: dict[str, Tally] = {"a": Tally()}

    def __getitem__(self, key: str) -> borrow[Tally]:
        return self.held[key]

    def __setitem__(self: inout[Self], key: str, value: own[Tally]) -> None:
        self.held[key] = value


def main() -> None:
    shelf = Shelf()
    shelf["a"] += 2
    print(shelf["a"].n)


if __name__ == "__main__":
    main()
