from collections.abc import Callable


def early(f: Callable[[int], int] = later) -> int:
    return f(1)


def later(n: int) -> int:
    return n


def wrong(f: Callable[[int], str] = later) -> str:
    return f(1)


def main() -> None:
    print(early(), wrong())


if __name__ == "__main__":
    main()
