from typing import Self

from typethon import inout


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.depth: int = 0

    def __enter__(self: inout[Self]) -> Self:
        self.depth += 1
        print("enter", self.name, self.depth)
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.depth -= 1
        if exc_type is None:
            print("exit", self.name, self.depth)
        else:
            print("unwind", self.name, self.depth)


def early(n: int) -> int:
    with Guard("early") as g:
        if n > 0:
            return n
        print("fell through", g.name)
    return 0


def loop() -> None:
    for i in range(5):
        with Guard("loop") as g:
            if i == 1:
                continue
            if i == 3:
                break
            print("body", i, g.name)
    print("loop done")


def failing(n: int) -> int:
    try:
        with Guard("failing") as g:
            if n == 0:
                raise ValueError("boom")
            print("ok", g.name)
    except ValueError as e:
        print("caught", e)
        return -1
    return n


def two() -> None:
    with Guard("outer") as a, Guard("inner") as b:
        print(a.name, b.name)


def nested_return(n: int) -> str:
    with Guard("one") as a:
        with Guard("two") as b:
            if n > 1:
                return a.name + b.name
    return "none"


def main() -> None:
    print(early(3))
    print(early(0))
    loop()
    print(failing(0))
    print(failing(4))
    two()
    print(nested_return(2))
    print(nested_return(0))


if __name__ == "__main__":
    main()
