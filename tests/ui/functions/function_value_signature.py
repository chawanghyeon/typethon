from collections.abc import Callable, Iterator
from typethon import inout


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


def label(s: str) -> int:
    return len(s)


def bump(n: inout[int]) -> int:
    n += 1
    return n


def counted(n: int) -> Iterator[int]:
    yield n


def wrong_type() -> None:
    print(apply(label, 1))


def changes() -> None:
    print(apply(bump, 1))


def generator() -> None:
    print(apply(counted, 1))


def two_parameters() -> None:
    print(apply(lambda a, b: a + b, 1))


def builtin() -> None:
    print(apply(len, 1))


def main() -> None:
    wrong_type()
    changes()
    generator()
    two_parameters()
    builtin()


if __name__ == "__main__":
    main()
