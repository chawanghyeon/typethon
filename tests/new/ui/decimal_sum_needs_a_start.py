from decimal import Decimal


def total(prices: list[Decimal]) -> Decimal:
    return sum(prices)


def half(price: Decimal) -> Decimal:
    return price * 0.5


if __name__ == "__main__":
    print(total([Decimal("1.10"), Decimal("2.20")]), half(Decimal(3)))
