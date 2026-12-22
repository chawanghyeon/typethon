from collections.abc import Callable


def printed(f: Callable[[int], int]) -> None:
    print(f)


def inc(n: int) -> int:
    return n + 1


def shown() -> None:
    g = inc
    print(g)


def named_lambda() -> None:
    double = lambda n: n * 2  # noqa: E731
    print(double(2))


def main() -> None:
    printed(inc)
    shown()
    named_lambda()


if __name__ == "__main__":
    main()
