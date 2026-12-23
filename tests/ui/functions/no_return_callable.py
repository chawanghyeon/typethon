from collections.abc import Callable
from typing import NoReturn


def show(message: str) -> None:
    print(message)


def check(n: int, stop: Callable[[str], NoReturn]) -> int:
    if n > 0:
        return n
    stop("not above zero")


def main() -> None:
    print(check(1, show))


if __name__ == "__main__":
    main()
