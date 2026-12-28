from collections.abc import Callable
from typing import Self

from typethon import inout, own


def saved() -> None:
    print("saved")


def closed() -> None:
    print("closed")


class Button:
    def __init__(self, label: str, handler: own[Callable[[], None]]) -> None:
        self.label: str = label
        self.handler: Callable[[], None] = handler

    @property
    def on_click(self) -> Callable[[], None]:
        print("click", self.label)
        return self.handler


class Quiet(Button):
    @property
    def on_click(self) -> Callable[[], None]:
        return lambda: print("quiet")


class Scale:
    def __init__(self, by: int) -> None:
        self.by: int = by

    def __call__(self, n: int) -> int:
        return n * self.by


class Ruler:
    def __init__(self, unit: int) -> None:
        self.unit: int = unit
        self.asked: int = 0

    @property
    def scaled(self) -> Callable[[int], int]:
        print("scaled")
        unit = self.unit
        return lambda n: n * unit

    @property
    def scale(self) -> Scale:
        return Scale(self.unit + 1)

    def ask(self: inout[Self]) -> int:
        self.asked += 1
        print("asked", self.asked)
        return self.asked


def press(button: Button) -> None:
    button.on_click()


def main() -> None:
    for button in [Button("save", saved), Button("close", closed)]:
        print("press", button.label)
        button.on_click()
    press(Quiet("off", closed))
    ruler, other = Ruler(3), Ruler(1)
    print(ruler.scaled(4), ruler.scale(4))
    print(ruler.scaled(other.ask()) + ruler.scaled(other.ask()))


if __name__ == "__main__":
    main()
