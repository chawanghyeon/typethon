from collections.abc import Generator, Iterator
from dataclasses import dataclass


@dataclass
class Node:
    value: int
    children: list["Node"]

    def walk(self) -> Generator[int, None, int]:
        total = self.value
        yield self.value
        for child in self.children:
            total += yield from child.walk()
        return total


def digits(n: int) -> Generator[int, None, int]:
    if n < 10:
        yield n
        return 1
    count = yield from digits(n // 10)
    yield n % 10
    return count + 1


def names(depth: int) -> Generator[str, None, list[str]]:
    if depth == 0:
        return ["leaf"]
    yield f"down {depth}"
    held = yield from names(depth - 1)
    held.append(f"level {depth}")
    return held


def report(tree: Node) -> Iterator[str]:
    seen: list[int] = []
    total = 0
    it = tree.walk()
    for value in it:
        seen.append(value)
        total += value
    yield f"{seen} {total}"
    held = yield from names(3)
    yield ", ".join(held)


def summed(tree: Node) -> Iterator[int]:
    total = yield from tree.walk()
    yield total * 100


def counted(n: int) -> Iterator[int]:
    count = yield from digits(n)
    yield -count


def main() -> None:
    tree = Node(1, [Node(2, [Node(3, [])]), Node(4, [])])
    print(list(report(tree)))
    print(list(summed(tree)))
    print(list(counted(90210)), list(counted(7)))
    for name in names(2):
        print(name)
        break


if __name__ == "__main__":
    main()
