from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Handler:
    run: Callable[[int], int]


def inc(n: int) -> int:
    return n + 1


def main() -> None:
    print(Handler(inc))


if __name__ == "__main__":
    main()
