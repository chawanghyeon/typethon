from typing import TypeVar

from typethon import own

W = TypeVar("X")


def same(x: own[W]) -> W:
    return x


def main() -> None:
    print(same(1))


if __name__ == "__main__":
    main()
