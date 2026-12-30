from collections.abc import Iterator

from typethon import inout


def evens(xs: list[int]) -> Iterator[int]:
    for x in xs:
        if x % 2 == 0:
            yield x


def grows() -> None:
    xs = [1, 2, 3, 4]
    for x in evens(xs):
        xs.append(x)


def outlives() -> None:
    it = evens([1, 2])
    print(next(it, 0))


def held() -> None:
    xs = [2, 4]
    it = evens(xs)
    xs.clear()
    print(next(it, 0))


def drained(xs: inout[list[int]]) -> Iterator[int]:
    while xs:
        yield xs.pop()


def read_while_drained() -> None:
    stack = [1, 2]
    for x in drained(stack):
        print(x, len(stack))


def main() -> None:
    grows()
    outlives()
    held()
    read_while_drained()


if __name__ == "__main__":
    main()
