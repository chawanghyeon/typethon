import copy
from dataclasses import dataclass
from typing import Any

from typethon import borrow


@dataclass
class Item:
    name: str
    tags: list[str]


def shown(item: Item | None) -> str:
    return "-" if item is None else f"{item.name}:{len(item.tags)}"


def either(value: Item | list[str]) -> str:
    return value.name if isinstance(value, Item) else ",".join(value)


def first(items: list[Item]) -> borrow[Item]:
    return items[0]


def total(result: dict[str, Any]) -> str:
    summary = result.get("summary", {})
    return f"{summary.get('total', result.get('total', 0))}"


def main() -> None:
    spare = Item("spare", ["a"])
    items = {"x": Item("x", ["b", "c"]), "y": Item("y", [])}
    lists = {"x": ["b", "c"]}
    print(shown(items.get("x", spare)), shown(items.get("z", spare)), shown(items.get("z")))
    print(shown(items.get("z", Item("new", ["n"]))), shown(items.get("x", Item("new", ["n"]))))
    print(either(items.get("x", spare)), either(items.get("q", items.get("y", spare))))
    print(either(lists.get("x", ["none"])), either(lists.get("w", ["none"])))
    rows = [copy.deepcopy(spare)]
    print(shown(first(rows)), either(first(rows)))
    print(shown(items.get("x", spare) if len(rows) == 1 else spare))
    print(total({"total": 11}), total({"summary": {"total": 2}, "total": 5}), total({}))
    held: dict[str, Any] = {"a": [1], "b": {"c": None}}
    inner = held.get("b", {})
    print(inner.get("c", held.get("a", 0)), inner.get("d", held.get("a", 0)), inner.get("d", held.get("z", "z")))


if __name__ == "__main__":
    main()
