from enum import Enum, IntEnum


class Order:
    class Status(Enum):
        OPEN = "open"
        DONE = "done"

    class Part:
        class Size(IntEnum):
            SMALL = 1
            LARGE = 2

        def __init__(self, size: int) -> None:
            self.size: Order.Part.Size = Order.Part.Size(size)

    def __init__(self, status: str) -> None:
        self.status: Order.Status = Order.Status(status)


class Color(Enum):
    RED = "red"


def of_order(text: str) -> None:
    try:
        order = Order(text)
        print(order.status, repr(order.status), order.status.name)
    except ValueError as e:
        print("ValueError:", e)


def of_part(size: int) -> None:
    try:
        print(repr(Order.Part(size).size))
    except ValueError as e:
        print("ValueError:", e)


def of_function(text: str) -> None:
    class Shade(Enum):
        DARK = "dark"

    try:
        print(Shade(text), Color(text))
    except ValueError as e:
        print("ValueError:", e)


def main() -> None:
    for text in ("open", "gone"):
        of_order(text)
    for size in (2, 3):
        of_part(size)
    for text in ("dark", "light"):
        of_function(text)


if __name__ == "__main__":
    main()
