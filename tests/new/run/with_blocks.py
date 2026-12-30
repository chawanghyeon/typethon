from collections.abc import Iterator
from contextlib import contextmanager
from types import TracebackType
from typing import Self

from typethon import inout


class Timer:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.count: int = 0

    def __enter__(self: inout[Self]) -> Self:
        self.count += 1
        print("enter", self.name)
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.count += 10
        print("exit", self.name, exc is None)


class Hush:
    def __enter__(self) -> str:
        return "hush"

    def __exit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> bool:
        if kind is None:
            return False
        print("saw", kind.__name__, exc, issubclass(kind, KeyError))
        return isinstance(exc, ValueError)


class Quiet:
    def __enter__(self) -> None:
        print("in")

    def __exit__(self, *args: object) -> None:
        print("out")


@contextmanager
def opened(name: str) -> Iterator[list[str]]:
    items = [name]
    print("open")
    try:
        yield items
    finally:
        print("close", items)


@contextmanager
def forgiving() -> Iterator[None]:
    try:
        yield
    except ValueError as err:
        print("forgave", err)


@contextmanager
def number() -> Iterator[int]:
    yield 7
    print("after seven")


def early(n: int) -> int:
    for i in range(5):
        with Quiet():
            if i == 0:
                continue
            if i == n:
                return i
            if i == 3:
                break
    return -1


def main() -> None:
    with Timer("a") as t, Timer("b"):
        print(t.count)
    print(t.count)
    with Hush() as word:
        print(word)
        raise ValueError("bad")
    try:
        with Hush():
            raise KeyError("k")
    except KeyError as err:
        print("got", err)
    print(early(1), early(4))
    with opened("x") as items:
        items.append("y")
        print(len(items))
    with forgiving():
        raise ValueError("no")
    with number() as n:
        print(n)
    try:
        with opened("z") as items2, number():
            print(items2)
            raise RuntimeError("deep")
    except RuntimeError as err:
        print("caught", err)
    timer = Timer("kept")
    with timer:
        pass
    print(timer.count)


if __name__ == "__main__":
    main()
