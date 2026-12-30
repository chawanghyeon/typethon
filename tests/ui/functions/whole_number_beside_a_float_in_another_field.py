from collections import deque


class Shelf:
    def __init__(self, stock: int):
        self.stock: int = stock
        self.pipeline = deque()

    def order(self, today: int, amount, lead: int):
        self.pipeline.append((today + lead, amount))
        self.stock += round(12.5 + 0.4 * amount)


def main():
    shelf = Shelf(3)
    shelf.order(1, pick(3), 3)
    print(len(shelf.pipeline))


def pick(n):
    return n


if __name__ == "__main__":
    main()
