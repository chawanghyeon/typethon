from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Tree(Generic[T]):
    value: T
    kids: "list[Tree[list[T]]]"


def main() -> None:
    print(Tree(1, []))


if __name__ == "__main__":
    main()
