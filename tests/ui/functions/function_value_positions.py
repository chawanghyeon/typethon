from collections.abc import Callable


def inc(n: int) -> int:
    return n + 1


def kept(f: Callable[[int], int], x: int) -> int:
    g = f
    return g(x)


def printed(f: Callable[[int], int]) -> None:
    print(f)


def stored() -> None:
    g = inc
    print(g(1))


def listed() -> None:
    handlers = [inc]
    print(len(handlers))


def named_lambda() -> None:
    double = lambda n: n * 2  # noqa: E731
    print(double(2))


def main() -> None:
    print(kept(inc, 1))
    printed(inc)
    stored()
    listed()
    named_lambda()


if __name__ == "__main__":
    main()
