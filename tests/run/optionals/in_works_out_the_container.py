from typing import Self

from typethon import inout


def items(tag: str) -> list[int]:
    print("items", tag)
    return [1, 2]


def names() -> dict[str, int]:
    print("names")
    return {"a": 1}


def bound(n: int) -> int:
    print("bound", n)
    return n


def wanted(n: int) -> int | None:
    print("wanted", n)
    return n if n > 0 else None


def look(n: int | None, name: str | None) -> None:
    print(n in items("in"), n not in items("not in"))
    print(n in range(bound(3)), n not in range(bound(1), bound(9)), n in range(5))
    print(name in names())
    if n in items("if"):
        print("held", n + 1)


class Reader:
    def __init__(self) -> None:
        self.words: list[str] = ["a", "a", "b"]
        self.at: int = 0
        self.word: str | None = None

    def advance(self: inout[Self]) -> None:
        self.word = self.words[self.at] if self.at < len(self.words) else None
        self.at += 1


def read() -> None:
    reader = Reader()
    reader.advance()
    while reader.word in names():
        print("read", reader.word.upper())
        reader.advance()


def main() -> None:
    look(2, "a")
    look(None, None)
    print(wanted(1) in items("call"), wanted(0) in items("call"))
    read()
    given: list[int | None] = [1, None, 5]
    for n in given:
        while n in items("while"):
            n = None  # noqa: PLW2901


if __name__ == "__main__":
    main()
