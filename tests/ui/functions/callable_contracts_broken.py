from collections.abc import Callable

from typethon import inout, own


def add(xs: inout[list[int]]) -> None:
    xs.append(1)


def eat(xs: own[list[int]]) -> int:
    return len(xs)


def read(f: Callable[[list[int]], None], xs: list[int]) -> None:
    f(xs)


def both(f: Callable[[inout[list[int]], list[int]], None], xs: inout[list[int]]) -> None:
    f(xs, xs)


def lent(f: Callable[[inout[list[int]]], None], xs: list[int]) -> None:
    f(xs)


def twice(f: Callable[[own[list[int]]], int], xs: own[list[int]]) -> int:
    return f(xs) + f(xs)


def main() -> None:
    read(add, [1])
    print(twice(eat, [1]))


if __name__ == "__main__":
    main()
