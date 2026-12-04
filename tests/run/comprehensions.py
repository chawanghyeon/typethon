from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float
    qty: int


def main() -> None:
    xs = [3, 1, 4, 1, 5]
    print([x * x for x in xs], [x for x in xs if x > 1 if x != 4], [c for c in "héllo" if c != "l"])
    grid = [[r * 3 + c for c in range(3)] for r in range(2)]
    print(grid, [v for row in grid for v in row if v % 2 == 0])
    items = [Item("apple", 0.5, 10), Item("soap", 2.0, 3)]
    names = [str(i.name) for i in items]
    cheap = [i.qty for i in items if i.price < 1.0]
    print(names, cheap, [(i, str(n)) for i, n in enumerate(names)])
    x = "outer"
    doubled = [x + x for x in names]
    print(x, doubled, [x + "?" for x in [x + "!"]])
    for k in range(3):
        print(str(k) + "-" + ",".join(names), [k + n for n in range(k)], len([1 for s in names if len(s) > k]))
    print([n for n in range(3)], [n for n in [0.5, 1.5]], len([[0] for _ in range(2)]))


if __name__ == "__main__":
    main()
