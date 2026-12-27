from typing import Self

from typethon import inout


class Widget:
    def __init__(self, name: str) -> None:
        self.name: str = f"{type(self).__name__} {name}"
        self.log: list[str] = []
        self.setup()

    def setup(self: inout[Self]) -> None:
        self.log.append(self.kind())

    def kind(self) -> str:
        return "widget"


class Button(Widget):
    def __init__(self, name: str, width: int) -> None:
        super().__init__(name)
        self.width: int = width

    def kind(self) -> str:
        return "button"


def main() -> None:
    b = Button("b", 3)
    print(b.name, b.log, b.width)


if __name__ == "__main__":
    main()
