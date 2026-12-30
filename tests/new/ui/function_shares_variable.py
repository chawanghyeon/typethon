from collections.abc import Callable
from typethon import inout


def run(f: Callable[[], int], xs: inout[list[int]]) -> int:
    return f()


def keeps(f: Callable[[], int]) -> Callable[[], int]:
    return f


def main() -> None:
    xs = [1]
    print(run(lambda: len(xs), xs))
    n = 0
    out: list[Callable[[], int]] = []
    for i in range(3):
        out.append(lambda: i)

    def inc() -> int:
        nonlocal n
        n += 1
        return n

    g: Callable[[], int] = inc
    n += 1
    ys = [1]
    h: Callable[[], int] = lambda: len(ys)
    print(h(), ys, g())


if __name__ == "__main__":
    main()
