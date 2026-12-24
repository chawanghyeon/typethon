from collections.abc import Callable


def applied(f: Callable[[int], int], n: int) -> int:
    return f(n)


def scaled(n: int, *, by: int) -> int:
    return n * by


def added(n: int, other: int) -> int:
    return n + other


def keyword() -> None:
    print(applied(scaled, 1))


def positional() -> None:
    print(applied(added, 1))


def main() -> None:
    keyword()
    positional()


if __name__ == "__main__":
    main()
