from dataclasses import dataclass


@dataclass
class Cell:
    tag: str
    items: list[int]


def tags(cells: tuple[Cell, ...]) -> list[str]:
    return [c.tag for c in cells]


def main() -> None:
    cells: tuple[Cell, ...] = (Cell("a", [1]), Cell("b", []))
    cells[0].items.append(2)
    cells[1].tag = "z"
    print(cells, tags(cells), len(cells))
    rows: tuple[list[int], ...] = ([1, 2], [3])
    rows[1].append(4)
    print(rows, [sum(r) for r in rows], rows == ([1, 2], [3, 4]))
    nested: tuple[tuple[str, ...], ...] = (("x",), (), ("y", "z"))
    lookup = {nested: 1}
    print(nested, nested[2][1], lookup[(("x",), (), ("y", "z"))])
    kept = [cells]
    print(kept[0][1].tag)


if __name__ == "__main__":
    main()
