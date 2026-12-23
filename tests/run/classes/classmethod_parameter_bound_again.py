from collections.abc import Callable


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    @classmethod
    def make(cls, n: int) -> "Box":
        return cls(apply(lambda cls: cls + 1, n))


def main() -> None:
    print(Box.make(2).n)


if __name__ == "__main__":
    main()
