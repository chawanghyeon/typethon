from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    item: T
    tags: list[T] = field(default_factory=list)
    weight: int = field(default=1, kw_only=True)


@dataclass
class Big(Box[T]):
    extra: T | None = None
    pair: tuple[T, int] | None = None


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []


@dataclass
class Holder(Generic[T]):
    first: T
    names: dict[str, T] = field(default_factory=dict)
    stack: Stack[T] = field(default_factory=Stack)

    def count(self) -> int:
        return len(self.names) + len(self.stack.items)


def main() -> None:
    print(Box(True), Box(1), Box(1.0, [2.0]), Box("a", weight=3))
    big = Big(2, [3], 4, (5, 6), weight=7)
    print(big, big == Big(2, [3], 4, (5, 6), weight=7), big == Big(2, [3], None, weight=7))
    print(Big(Box(False), extra=Box(True, [False])))
    nested = Box([Box(1), Box(2, weight=2)])
    print(nested, nested == Box([Box(1), Box(2)]))
    print(Holder("a").count(), Holder(1, {"b": 2}).count())


if __name__ == "__main__":
    main()
