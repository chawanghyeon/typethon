from collections.abc import Callable
from typing import Self

from typethon import inout


class Meter:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.count: int = 0
        self.show: Callable[[], str] = lambda: f"{self.name} at {self.count}"

    def add(self: inout[Self], n: int) -> None:
        self.count += n


class Label:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.show: Callable[[], str] = lambda: self.text.upper()


class Door:
    def __init__(self) -> None:
        self.state: str = "shut"
        self.show: Callable[[], str] = lambda: self.state


class Gate(Door):
    def __init__(self) -> None:
        super().__init__()
        self.state = "open"


class Other:
    def __init__(self) -> None:
        self.text: str = ""

    def write(self: inout[Self], text: str) -> None:
        self.text = text


def main() -> None:
    meter = Meter("gas")
    print(meter.show())
    meter.add(3)
    print(meter.count, meter.show())
    print(Label("a").show(), Gate().show())
    other = Other()
    other.write("b")
    print(other.text)


if __name__ == "__main__":
    main()
