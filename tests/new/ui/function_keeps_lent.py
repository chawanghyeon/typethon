from collections.abc import Callable
from typethon import inout


def run(f: Callable[[], int], xs: inout[list[int]]) -> int:
    xs.append(1)
    return f()


def keeps(f: Callable[[], int]) -> Callable[[], int]:
    return f


def lends(xs: list[int]) -> Callable[[], int]:
    return lambda: len(xs)


def main() -> None:
    xs = [1]
    print(run(lambda: len(xs), xs))
    ys = [1]
    h: Callable[[], int] = lambda: len(ys)
    print(h(), ys)


if __name__ == "__main__":
    main()
