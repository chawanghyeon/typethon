from typing import TypeVar

from typethon import borrow

__all__ = ["DEFAULTS", "LIMIT", "T", "first", "main"]

T = TypeVar("T")
DEFAULTS = ["a", "b"]
LIMIT = 3


def first(items: list[T]) -> borrow[T]:
    return items[0]


def main() -> None:
    print(first(DEFAULTS), first([4, 5]), LIMIT)


if __name__ == "__main__":
    main()
