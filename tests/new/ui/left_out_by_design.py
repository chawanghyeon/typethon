from typing import Final

MISSING = object()


class Shape:
    def area(self) -> float: ...


class V:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, other: int) -> "V":
        return NotImplemented


def main() -> None:
    n: Final = 3
    xs = [1, 2, 3]
    xs[1:] += [4]
    print(n, xs, vars(V(1)), type("A", (), {}))


if __name__ == "__main__":
    main()
