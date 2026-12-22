from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Node:
    value: int
    label: str
    after: Node | None


def next_one(n: int) -> int | None:
    if n > 2:
        return n
    return None


def lookup(i: int) -> str | None:
    if i >= 2:
        return "item" + str(i)
    return None


def wait(start: int) -> int:
    n = start
    x = next_one(n)
    while x is None:
        n += 1
        x = next_one(n)
    return x + 1


def named(start: int) -> str:
    i = start
    name = lookup(i)
    while name is None:
        i += 1
        name = lookup(i)
    return name + "!"


def search(start: int) -> int:
    n = start
    x: int | None = None
    while True:
        x = next_one(n)
        if x is not None:
            break
        n += 1
    return x * 2


def climb(limit: int) -> int:
    cur = next_one(limit)
    if cur is None:
        return -1
    total = 0
    for step in range(3):
        total += cur
        cur = cur + step
    return total + cur


def again(limit: int) -> int:
    cur = next_one(limit)
    if cur is None:
        return -1
    total = 0
    for step in range(3):
        total += cur
        cur = next_one(step)
        if cur is None:
            cur = 7
    return total + cur


def total(node: Node | None) -> int:
    count = 0
    while node is not None:
        count += node.value
        node = node.after
    return count


def labels(node: Node | None) -> str:
    out = ""
    while node is not None:
        out += node.label + ";"
        node = node.after
    return out


def last_label(node: Node) -> str:
    while node.after is not None:
        node = node.after
    return node.label


def main() -> None:
    print(wait(0), wait(5), named(0), named(4), search(0), search(9))
    print(climb(1), climb(5), again(1), again(5))
    head = Node(1, "a", Node(2, "b", Node(3, "c", None)))
    print(total(head), labels(head), last_label(head), total(None), labels(None))
    print(head.label, head.value)


if __name__ == "__main__":
    main()
