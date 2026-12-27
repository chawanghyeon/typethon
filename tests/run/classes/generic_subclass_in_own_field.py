from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Node(Generic[T]):
    value: T
    next: "Node[T] | None" = None

    def label(self) -> str:
        return f"node {self.value}"


@dataclass
class Tagged(Node[T]):
    tag: str = ""

    def label(self) -> str:
        return f"{self.tag} {self.value}"


def labels(head: Node[int]) -> list[str]:
    out: list[str] = []
    node: Node[int] | None = head
    while node is not None:
        out.append(node.label())
        node = node.next
    return out


def main() -> None:
    chain: Node[int] = Node(1, Tagged(2, Node(3), "mid"))
    print(labels(chain))
    print(chain)
    print(labels(Tagged(7, Tagged(8, None, "in"), "out")))
    words: Node[str] = Tagged("a", Node("b"), "first")
    print(words.label(), words)


if __name__ == "__main__":
    main()
