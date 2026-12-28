from enum import IntEnum, StrEnum


class Kind(IntEnum):
    A = 1
    B = 2


class Word(StrEnum):
    X = "x"


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    @property
    def kind(self) -> Kind:
        return Kind(self.n)

    @property
    def word(self) -> Word:
        return Word.X


def main() -> None:
    b = Box(2)
    print(b.kind == 2, 2 == b.kind, b.kind == Kind.B, b.kind < 3, b.kind + 1, b.kind in [1, 2])
    print(b.word == "x", b.word + "y", "x" in b.word)
    n: int = b.kind
    print(n)


if __name__ == "__main__":
    main()
