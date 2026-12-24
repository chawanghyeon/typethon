from __future__ import annotations

from typing import Self

from typethon import inout


class Node:
    def __init__(self, key: int, value: int) -> None:
        self.key: int = key
        self.value: int = value
        self.left: Node | None = None
        self.right: Node | None = None

    def insert(self: inout[Self], key: int, value: int) -> None:
        if key < self.key:
            if self.left is None:
                self.left = Node(key, value)
            else:
                self.left.insert(key, value)
        elif key > self.key:
            if self.right is None:
                self.right = Node(key, value)
            else:
                self.right.insert(key, value)
        else:
            self.value = value

    def contains(self, key: int) -> bool:
        if key == self.key:
            return True
        if key < self.key:
            return self.left is not None and self.left.contains(key)
        return self.right is not None and self.right.contains(key)

    def total(self) -> int:
        result = self.value
        if self.left is not None:
            result += self.left.total()
        if self.right is not None:
            result += self.right.total()
        return result

    def depth(self) -> int:
        left = 0 if self.left is None else self.left.depth()
        right = 0 if self.right is None else self.right.depth()
        return max(left, right) + 1


def build(n: int, seed: int) -> Node:
    root = Node(seed, 0)
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        root.insert(seed, i % 1000)
    return root


def count_found(root: Node, n: int, seed: int) -> int:
    found = 0
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        if root.contains(seed + i % 2):
            found += 1
    return found


def main() -> None:
    n_keys = 10000
    root = build(n_keys, 42)
    print(root.total(), root.depth(), count_found(root, n_keys, 42))


if __name__ == "__main__":
    main()
