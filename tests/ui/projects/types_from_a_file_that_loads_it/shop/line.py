class Line:
    def __init__(self, name: str, price: int) -> None:
        self.name: str = name
        self.price: int = price

    def show(self, cart) -> None:
        print(self.name, self.price, cart.total)
