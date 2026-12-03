import copy
from dataclasses import dataclass


@dataclass
class Box:
    tag: str
    rows: list[list[int]]


def main() -> None:
    a = Box("a", [[1], [2]])
    b = copy.deepcopy(a)
    b.rows[0].append(9)
    b.tag += "!"
    s = str(b.tag)
    grid = copy.deepcopy(a.rows)
    grid[1].append(5)
    names = ["x", "y"]
    kept = names.copy()
    kept.append("z")
    print(a.rows, a.tag, b.rows, b.tag, s, grid, names, kept)


if __name__ == "__main__":
    main()
