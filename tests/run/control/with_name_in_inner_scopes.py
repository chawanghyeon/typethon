from typing import Self

from typethon import inout


class Span:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("exit", self.name, exc_type is None)


class Step:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> None:
        print("enter", self.name)

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("exit", self.name)


class Reader:
    def __init__(self) -> None:
        self.n: int = 0

    def read(self: inout[Self]) -> int:
        self.n += 1
        return self.n


def aliased() -> None:
    with Span("outer") as s:
        print([s * 2 for s in range(3)])
        print(sorted([2, 3, 1], key=lambda s: -s))

        def twice(s: str) -> str:
            return s + s

        print(twice("ab"), s.name)


def rebound() -> None:
    step = Step("first")
    with step:
        print((step := Step("second")).name)
    print("after", step.name)


def counted() -> None:
    r = Reader()
    for n in iter(r.read, 3):
        print([r * n for r in range(3)])


def main() -> None:
    aliased()
    rebound()
    counted()


if __name__ == "__main__":
    main()
