import copy
from dataclasses import dataclass


@dataclass
class Cart:
    items: list[str]


def main() -> None:
    rows = [[1], [2]]
    again = copy.copy(rows)
    again[0].append(3)
    cart = Cart(["pen"])
    other = copy.copy(cart)
    other.items.append("ink")
    print(rows, again, cart, other)


if __name__ == "__main__":
    main()
