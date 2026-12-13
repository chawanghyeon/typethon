from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Handler:
    run: Callable[[int], int]


def main() -> None:
    pass


if __name__ == "__main__":
    main()
