from enum import Enum
from typing import Self

from typethon import inout


class Order:
    class Status(Enum):
        OPEN = "open"
        PAID = "paid"

    class Line:
        def __init__(self, sku: str, qty: int) -> None:
            self.sku = sku
            self.qty = qty

        def total(self, price: int) -> int:
            return self.qty * price

    def __init__(self, status: Status) -> None:
        self.status = status

    def pay(self: inout[Self]) -> None:
        self.status = Order.Status.PAID


def main() -> None:
    order = Order(Order.Status.OPEN)
    print(order.status, order.status.value)
    order.pay()
    line = Order.Line("a", 3)
    print(order.status, line.total(5), Order.Status("open"), line.sku)


if __name__ == "__main__":
    main()
