from typing import TypeVar


class Animal:
    def __init__(self, n: int) -> None:
        self.n: int = n


T = TypeVar("T", bound=Animal)
N = TypeVar("N", int, str)


def keep(x: T) -> int:
    return 3


def two(x: N) -> N:
    return x


def main() -> None:
    print(keep("a"), two(2.5))


if __name__ == "__main__":
    main()
