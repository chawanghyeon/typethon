from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Order:
    name: str
    tags: list[str] = field(default_factory=list)
    lines: dict[str, list[int]] = field(default_factory=dict)
    note: str | None = None


@dataclass
class Report:
    title: str
    tags: list[str]
    lines: dict[str, list[int]]


def made(name: str) -> Order:
    return Order(name, [name, "x"], {"a": [1, 2]}, "n")


def convert(name: str) -> Report:
    order = made(name)
    return Report(order.name, order.tags, order.lines)


def partly(name: str, keep: bool) -> list[str]:
    order = made(name)
    if keep:
        kept = order.tags
        print(order.name, order.lines)
        rows = [kept]
        return rows[0].copy()
    return [order.name]


def refilled(name: str) -> Order:
    order = made(name)
    rows = [order.tags]
    order.tags = ["again"]
    rows.append(order.tags)
    order.tags = []
    print(rows)
    return order


def looped() -> None:
    found: list[list[str]] = []
    for i in range(3):
        order = made(str(i))
        found.append(order.tags)
        if i == 1:
            continue
        print(order.name, order.note)
    print(found)


def fails(name: str) -> None:
    order = made(name)
    rows = [order.tags]
    if name == "bad":
        raise ValueError(name + str(len(rows)))
    print(rows, order.lines)


def main() -> None:
    print(convert("c"))
    print(partly("p", True), partly("q", False))
    print(refilled("r"))
    looped()
    for name in ("good", "bad"):
        try:
            fails(name)
        except ValueError as e:
            print("failed", e)
    pair = ([1, 2], [3])
    first = [pair[0]]
    print(first, pair[1])


if __name__ == "__main__":
    main()
