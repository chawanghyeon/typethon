from typing import Self

from typethon import inout, own


class App:
    def __init__(self, port: int) -> None:
        self.port: int = port
        self.log: list[str] = []


class Handler:
    def __init__(self, app: own[App]) -> None:
        self.app: App = app

    def hit(self: inout[Self]) -> None:
        self.app.log.append("hit")
        self.app.port += 1


class Box:
    def __init__(self, items: own[list[int]]) -> None:
        self.items: list[int] = items


def fill(b: inout[Box]) -> None:
    b.items.append(9)


def one() -> None:
    app = App(3)
    h = Handler(app)
    h.hit()
    print(app.port, app.log)


def two() -> None:
    xs = [1]
    b = Box(xs)
    fill(b)
    held = [b]
    for x in held:
        x.items.append(4)
    print(xs, b.items)


def main() -> None:
    one()
    two()


if __name__ == "__main__":
    main()
