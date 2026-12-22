from dataclasses import dataclass


@dataclass
class Order:
    name: str
    tags: list[str]


def again() -> None:
    order = Order("a", [])
    rows = [order.tags]
    print(rows, order.tags)


def whole() -> None:
    order = Order("a", [])
    rows = [order.tags]
    print(rows, order)


def in_a_loop() -> None:
    order = Order("a", [])
    rows: list[list[str]] = []
    for _ in range(2):
        rows.append(order.tags)
    print(rows)


def maybe(flag: bool) -> Order:
    order = Order("a", [])
    rows: list[list[str]] = []
    if flag:
        rows.append(order.tags)
    print(rows)
    return order


def of_a_parameter(order: Order) -> list[list[str]]:
    return [order.tags]


def main() -> None:
    again()
    whole()
    in_a_loop()
    print(maybe(True), of_a_parameter(Order("b", [])))


if __name__ == "__main__":
    main()
