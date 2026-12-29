from typing import Any


def add(stock: Any, name: str, count: int) -> None:
    stock["items"][name]["count"] += count


def main() -> None:
    stock: Any = {"items": {"pen": {"count": 1, "price": 0.5}}, "log": ["new"]}
    add(stock, "pen", 2)
    stock["items"]["pen"]["price"] *= 2.0
    stock["log"][0] += "er"
    print(stock)


if __name__ == "__main__":
    main()
