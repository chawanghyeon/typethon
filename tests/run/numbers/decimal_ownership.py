from decimal import Decimal


class Line:
    def __init__(self, name: str, price: Decimal, quantity: int) -> None:
        self.name: str = name
        self.price: Decimal = price
        self.quantity: int = quantity

    def cost(self) -> Decimal:
        return self.price * self.quantity


def grand_total(lines: list[Line]) -> Decimal:
    total = Decimal(0)
    for line in lines:
        total += line.cost()
    return total


def bump(price: Decimal, by: Decimal) -> Decimal:
    return price + by


def main() -> None:
    big = Decimal("123456789012345678901234567.8901234567890123456789")
    clone = big
    print(big, clone)
    lines = [Line("a", Decimal("19.99"), 3), Line("b", Decimal("0.05"), 100), Line("c", big, 1)]
    print(grand_total(lines))
    prices = [line.price for line in lines]
    prices.append(bump(prices[0], Decimal("0.01")))
    prices.sort()
    print(prices, len(prices))
    by_name = {line.name: line.price for line in lines}
    by_name["d"] = by_name["a"] * 2
    print(by_name)
    longer = [Decimal(10) ** 40, Decimal(10) ** 40 + 1, Decimal("1E+40") - 1]
    print(longer, max(longer), min(longer), sum(longer, Decimal(0)))
    names = [str(x) for x in prices[:2]]
    print(names)


if __name__ == "__main__":
    main()
