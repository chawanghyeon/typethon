from collections.abc import Callable


def later(n: int) -> int:
    return n


def wrong(f: Callable[[int], str] = later) -> str:
    return f(1)


def keep(f: Callable[[int], int] | None = later) -> int:
    return 0 if f is None else f(2)


def main() -> None:
    print(wrong(), keep())


if __name__ == "__main__":
    main()
