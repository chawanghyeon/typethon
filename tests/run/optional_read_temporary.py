import copy
from dataclasses import dataclass


@dataclass
class N:
    v: int


def value(x: N | None) -> int:
    if x is not None:
        return x.v
    return -1


def size(xs: list[int] | None) -> int:
    return len(xs) if xs is not None else 0


def main() -> None:
    n = N(5)
    print(value(None), value(N(2)), value(copy.deepcopy(n)), n.v)
    print(size([1, 2, 3]), size(None))


if __name__ == "__main__":
    main()
