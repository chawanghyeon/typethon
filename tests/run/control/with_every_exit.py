from collections.abc import Generator, Iterator
from contextlib import contextmanager
from typing import Self

from typethon import inout


class Span:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.steps: list[str] = []

    def __enter__(self: inout[Self]) -> Self:
        self.steps.append("in")
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.steps.append("fail" if exc_type is not None else "ok")
        print(self.name, self.steps)


@contextmanager
def section(name: str, sizes: list[int]) -> Generator[int, None, None]:
    print("open", name)
    try:
        yield sum(sizes)
    except IndexError as e:
        print("rethrow", e)
        raise ValueError("from " + name) from e
    print("close", name)


def find(rows: list[list[int]], wanted: int) -> str:
    for i, row in enumerate(rows):
        with Span(f"row{i}") as s, section("s" + str(i), row) as total:
            if not row:
                continue
            for cell in row:
                with Span("cell"):
                    if cell == wanted:
                        s.steps.append("hit")
                        return f"{i}:{total}"
                    if cell < 0:
                        break
    return "none"


def fails(k: int) -> int:
    with section("outer", [k]) as n:
        with Span("inner"):
            values = [1, 2]
            return values[k] + n


def numbers() -> Iterator[int]:
    with Span("gen") as s:
        for i in range(3):
            s.steps.append(str(i))
            yield i


def main() -> None:
    print(find([[], [1, 2, 3], [-1, 5]], 2))
    print(find([[-1, 4]], 4))
    print(fails(1))
    try:
        print(fails(9))
    except ValueError as e:
        print("caught", e)
    for n in numbers():
        print("n", n)
        if n == 1:
            break
    while True:
        with Span("loop"):
            try:
                with Span("try"):
                    raise KeyError("k")
            except KeyError as e:
                print("key", e)
            break
    print("done")


if __name__ == "__main__":
    main()
