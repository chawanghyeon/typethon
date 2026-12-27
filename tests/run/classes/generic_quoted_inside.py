from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Tree(Generic[T]):
    value: T
    kids: list["Tree[T]"] = field(default_factory=list)
    named: dict[str, "Tree[T]"] = field(default_factory=dict)

    def size(self) -> int:
        return 1 + sum(k.size() for k in self.kids) + sum(k.size() for k in self.named.values())

    def with_kids(self, kids: list["Tree[T]"]) -> int:
        return len(self.kids) + len(kids)


@dataclass
class IntTree(Tree[int]):
    def total(self) -> int:
        return self.value + sum(k.value for k in self.kids)


def values(trees: list["Tree[T]"]) -> list[int]:
    return [t.size() for t in trees]


def main() -> None:
    tree = IntTree(1, [Tree(2), Tree(3, [Tree(4)])], {"left": Tree(5)})
    print(tree.size(), tree.total())
    print(tree)
    more: list[Tree[int]] = [Tree(8), Tree(9)]
    print(tree.with_kids(more), values(more))


if __name__ == "__main__":
    main()
