from enum import Enum


class C(Enum):
    A = "a"
    B = "b"


def main() -> None:
    grid: dict[tuple[C, int], str] = {(C.A, 1): "x"}
    grid[(C.B, 2)] = "y"
    print(grid, (C.B, 2) in grid)
    xs = [C.B, C.A, C.B]
    print(xs, xs == [C.B, C.A, C.B], xs.count(C.B))
    try:
        raise KeyError(C.B)
    except KeyError as e:
        print("k", e)
    try:
        print(grid[(C.A, 9)])
    except KeyError as e:
        print("k2", e)


if __name__ == "__main__":
    main()
