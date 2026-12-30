from dataclasses import dataclass

from typethon import inout


@dataclass
class Order:
    due: str | None
    n: int = 0


def attempt(order: inout[Order], due: str) -> bool:
    order.n += 1
    order.due = None
    return due < "x"


class Desk:
    def __init__(self) -> None:
        self.order: Order = Order("c")
        self.log: list[str] = []

    def take(self: "inout[Desk]", order: inout[Order], due: str, n: int) -> None:
        self.log.append(f"{due}{n}")
        order.due = None


def shut(order: inout[Order]) -> str:
    order.due = None
    return "shut"


def both(a: str, order: inout[Order], due: str | None) -> None:
    print(a, order, due)


def main() -> None:
    order = Order("a")
    if order.due is not None:
        print(attempt(order, order.due))
    print(order)
    order.due = "b"
    if order.due is not None:
        print(attempt(due=order.due, order=order))
    desk = Desk()
    order.due = "e"
    if order.due is not None:
        desk.take(order, order.due, len(order.due))
    print(desk.log, order)
    order.due = "f"
    if order.due is not None:
        both(shut(order), order, order.due)


if __name__ == "__main__":
    main()
