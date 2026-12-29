class Cart:
    def __init__(self, count: int) -> None:
        self.count: int = count

    def total(self, line) -> int:
        return line.price * self.count
