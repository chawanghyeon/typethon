from __future__ import annotations

from typethon import inout


class Basket:
    def __init__(self) -> None:
        self.held: list[tuple[str, int]] = []

    def put(self: inout[Basket], name: str, count: int) -> None:
        self.held.append((name, count))

    def items(self) -> list[tuple[str, int]]:
        return sorted(self.held)


def numbered(prices: dict[str, float]) -> list[str]:
    return [f"{i}. {name} {price:.2f}" for i, (name, price) in enumerate(prices.items(), 1)]


def pairs(prices: dict[str, float]) -> list[str]:
    out: list[str] = []
    for item in prices.items():
        out.append(f"{item[0]}/{item[1]}")
    return out


class Prices:
    def __init__(self, table: dict[str, float]) -> None:
        self.table: dict[str, float] = {name: price for name, price in table.items()}

    def lines(self) -> list[str]:
        return [f"{i}{name}{price}" for i, (name, price) in enumerate(self.table.items())]


def main() -> None:
    basket = Basket()
    basket.put("pear", 2)
    basket.put("fig", 7)
    for name, count in basket.items():
        print(name, count)
    for i, (name, count) in enumerate(basket.items()):
        print(i, name, count)
    prices = {"pear": 0.5, "fig": 0.25, "kiwi": 1.0}
    del prices["pear"]
    prices["pear"] = 0.75
    for i, (name, price) in enumerate(prices.items()):
        print(i, name, price)
    print(numbered(prices))
    print(pairs(prices))
    print(Prices(prices).lines())
    for (name, price), mark in zip(prices.items(), "abc", strict=False):
        print(mark, name, price)


if __name__ == "__main__":
    main()
