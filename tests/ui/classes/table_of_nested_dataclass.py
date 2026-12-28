from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: int


@dataclass
class Order:
    items: list[Item]
    count: int


def main() -> None:
    order = Order([Item("pen", 2)], 3)
    print(order.__dict__)
    print(order.items[0].__dict__, vars(order))


if __name__ == "__main__":
    main()
