from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    qty: int


def reach(edges: dict[str, list[str]], node: str) -> list[str]:
    seen: list[str] = []
    for other in edges.get(node, []):
        seen.append(other)
    return seen


def degree(edges: dict[str, list[str]], node: str) -> int:
    return len(edges.get(node, []))


def label(stock: dict[str, Item], name: str) -> str:
    item = stock.get(name, Item("none", -1))
    return f"{item.name}:{item.qty}"


def total(nested: dict[str, dict[str, int]], a: str, b: str) -> int:
    return nested.get(a, {}).get(b, 0)


def graph() -> None:
    edges = {"a": ["b", "c"], "b": ["c"]}
    for node in ("a", "b", "z"):
        print(node, reach(edges, node), degree(edges, node))
    print(edges.get("a", []), edges.get("q", []), f"{edges.get('b', ['?'])}")
    mine = edges.get("a", [])
    print(len(mine), mine)
    spare = ["spare"]
    for node in ("a", "z"):
        print(edges.get(node, spare))
    print([len(edges.get(k, [])) for k in ("a", "b", "c")])
    print(edges)


def stocks() -> None:
    stock = {"nut": Item("nut", 5)}
    for name in ("nut", "bolt"):
        print(label(stock, name))
    nested = {"x": {"y": 2}}
    print(total(nested, "x", "y"), total(nested, "x", "q"), total(nested, "q", "y"))


def main() -> None:
    graph()
    stocks()


if __name__ == "__main__":
    main()
