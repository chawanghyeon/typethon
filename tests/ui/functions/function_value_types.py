from collections.abc import Callable
from typethon import inout


def made() -> Callable[[int], int]:
    return made()


def taking(f: inout[Callable[[int], int]]) -> None:
    pass


def main() -> None:
    pass


if __name__ == "__main__":
    main()
