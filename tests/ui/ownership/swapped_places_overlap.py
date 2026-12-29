from __future__ import annotations

from typethon import inout, own


class Node:
    def __init__(self, name: str, left: own[Node | None]) -> None:
        self.name: str = name
        self.left: Node | None = left


def turn(n: inout[Node]) -> None:
    if n.left is not None:
        n.left, n.left.left = n.left.left, n.left


def cells(grid: inout[list[list[list[int]]]], a: int, b: int) -> None:
    grid[a][0], grid[b][1] = grid[b][1], grid[a][0]


def main() -> None:
    root = Node("a", Node("b", Node("c", None)))
    turn(root)
    print(root.name)
    grid = [[[1], [2]], [[3], [4]]]
    cells(grid, 0, 1)
    print(grid)


if __name__ == "__main__":
    main()
