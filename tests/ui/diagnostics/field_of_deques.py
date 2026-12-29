from collections import defaultdict, deque


class Batch:
    def __init__(self, count: int) -> None:
        self.count = count


class Store:
    def __init__(self) -> None:
        self.shelves = {}

    def put(self, size, count):
        shelf = self.shelves.setdefault(size, deque())
        shelf.append(count)

    def total(self, size):
        return sum(n for n in self.shelves.get(size, deque()))

    def take(self, size):
        shelf = self.shelves[size]
        n = shelf.popleft()
        shelf.appendleft(n - 1)


def main() -> None:
    s = Store()
    s.put("x", 3)
    s.put("x", 4)
    s.take("x")
    print(s.total("x"), s.total("y"))


if __name__ == "__main__":
    main()
