from typing import Generic, Protocol, TypeVar

from typethon import own


class Named(Protocol):
    def name(self) -> str: ...


T = TypeVar("T", bound=Named)


class Dog:
    def name(self) -> str:
        return "dog"


class Box(Generic[T]):
    def __init__(self, item: own[T]) -> None:
        self.item: T = item

    def label(self) -> str:
        return self.item.name()


class DogBox(Box[Dog]):
    pass


def main() -> None:
    print(DogBox(Dog()).label())


if __name__ == "__main__":
    main()
