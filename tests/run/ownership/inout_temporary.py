from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    value: int
    after: "Node | None" = None


@dataclass
class Tally:
    seen: list[str]

    def add(self: inout["Tally"], word: str) -> int:
        self.seen.append(word)
        return len(self.seen)


def drain(xs: inout[list[int]]) -> int:
    total = 0
    while xs:
        total += xs.pop()
    return total


def grown(xs: inout[list[str]], word: str) -> int:
    xs.append(word)
    return len(xs)


def words() -> list[str]:
    return ["a", "b"]


def raise_all(node: inout[Node]) -> None:
    while node.after is not None:
        node.value += 1
        node = node.after
    node.value += 1


def main() -> None:
    print(drain([1, 2, 3]))
    print(drain([x * x for x in range(4)]))
    print(grown(words(), "c"), grown([], "d"))
    print(Tally(["x"]).add("y"))
    head = Node(1, Node(2, Node(3)))
    raise_all(head)
    raise_all(Node(7))
    print(head)


if __name__ == "__main__":
    main()
