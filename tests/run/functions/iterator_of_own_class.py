from collections.abc import Iterator


class Node:
    def __init__(self, value: int) -> None:
        self.value: int = value
        self.children: list[Node] = []

    def __iter__(self) -> Iterator[int]:
        yield self.value
        for c in self.children:
            yield from c


def main() -> None:
    r = Node(1)
    r.children.append(Node(2))
    r.children[0].children.append(Node(3))
    print(list(r))
    print([x + 1 for x in r], sum(r))


if __name__ == "__main__":
    main()
