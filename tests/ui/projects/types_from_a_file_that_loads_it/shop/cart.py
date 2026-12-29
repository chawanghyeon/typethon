from shop.line import Line


class Cart:
    def __init__(self) -> None:
        self.total: int = 0
        self.lines: list[Line] = []

    def add(self, name: str, price: int) -> None:
        self.lines.append(Line(name, price))
        self.total += price
        self.lines[-1].show(self)
