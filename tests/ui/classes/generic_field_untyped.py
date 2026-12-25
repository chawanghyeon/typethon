from typing import Generic, TypeVar

T = TypeVar("T")


class Box(Generic[T]):
    def __init__(self, item: T) -> None:
        self.item = item


class Names(Box[str]):
    pass


def main() -> None:
    print(Names("a").item, Box(3).item)


if __name__ == "__main__":
    main()
