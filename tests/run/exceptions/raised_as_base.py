from typing import Self

from typethon import inout, own


class Bad(Exception):
    def __init__(self, source: str) -> None:
        super().__init__("bad " + source)
        self.lines: list[int] = []

    def add(self: inout[Self], n: int) -> None:
        self.lines.append(n)


class Worse(Bad):
    def __init__(self, source: str) -> None:
        super().__init__(source + "!")
        self.lines = [0]


def note(e: own[Bad | None], n: int) -> Bad:
    if e is None:
        e = Bad("x")
    assert e is not None
    e.add(n)
    return e


def scan(xs: list[int]) -> int:
    e: Bad | None = None
    for x in xs:
        if x < 0:
            e = note(e, x)
    if e is not None:
        raise e
    return len(xs)


def first(kept: own[list[Bad]]) -> None:
    e: Bad = kept.pop()
    print(len(kept))
    raise e


def last_of(kept: own[list[Bad]]) -> None:
    try:
        first(kept)
    except Worse as err:
        print("worse", err, err.lines)
    except Bad as err:
        print("bad", err, err.lines)


def main() -> None:
    last_of([Bad("p"), Worse("q")])
    last_of([Worse("q"), Bad("p")])
    print(scan([1, 2]))
    try:
        raise Worse("y")
    except Bad as err:
        print(err, err.lines)
    try:
        print(scan([1, -2, -3]))
    except Bad as err:
        print(err, err.lines)


if __name__ == "__main__":
    main()
