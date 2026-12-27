from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")


class Box(Generic[T]):
    def __init__(self, item: own[T]) -> None:
        self.item = item


class Names(Box[str]):
    pass


def main() -> None:
    print(Names("a").item, Box(3).item)


if __name__ == "__main__":
    main()
