from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float
    qty: int


def main() -> None:
    xs = [3, 1, 4, 1, 5]
    items = [Item("apple", 0.5, 10), Item("pear", 0.75, 4), Item("soap", 2.0, 3)]
    print(sum(xs), sum(xs, 10), sum(x * x for x in xs), sum(i.qty for i in items if i.price < 1.0))
    print(sum([0.1] * 10, 0.0), sum((i.price * i.qty for i in items), 0.0), sum([1e100, 1.0, -1e100], 0.0))
    print(max(xs), min(xs), max(i.price for i in items), min(len(i.name) for i in items))
    print(max(["pear", "apple", "fig"]), min(str(i.name) for i in items), max([1.0, 3.0, 2.0]))
    print(any(x > 4 for x in xs), any(x > 5 for x in xs), all(x > 0 for x in xs), all(x > 1 for x in xs))
    print(any([False, True]), all([True, False]), any(i.name for i in items), all(s for s in ["a", ""]))
    print(sorted(x % 3 for x in xs), ", ".join(str(i.name) for i in items))
    print(", ".join(str(x) for x in xs), "".join(c for c in "héllo" if c != "l"))
    empty: list[int] = []
    print(sum(empty), any(x > 0 for x in empty), all(x > 0 for x in empty))


if __name__ == "__main__":
    main()
