from typing import Any


def total(rows: list[dict[str, Any]]) -> float:
    prices = [row["price"] for row in rows]
    return sum(prices, 0.0)


def main() -> None:
    rows: list[dict[str, Any]] = [{"price": 2.5}, {"price": 4.0}]
    print(total(rows))


if __name__ == "__main__":
    main()
