from collections import OrderedDict, defaultdict, deque


class Item:
    def __init__(self, name: str, size: int) -> None:
        self.name: str = name
        self.size: int = size


class Book:
    def __init__(self) -> None:
        self.places: defaultdict[str, list[int]] = defaultdict(list)
        self.queue: deque[Item] = deque()
        self.order: OrderedDict[str, Item] = OrderedDict()


def main() -> None:
    book = Book()
    book.places["ab"].append(1)
    longest = max(book.places, key=lambda w: (len(w), w))
    print(longest, sorted(book.places, key=lambda w: (-len(book.places[w]), w)))
    book.queue.append(Item("x", 3))
    book.queue.append(Item("y", 5))
    big = max(book.queue, key=lambda i: i.size)
    print(big.name, len(book.queue))
    book.order["b"] = Item("z", 1)
    first = min(book.order, key=lambda k: book.order[k].size)
    book.order["a"] = Item("w", 0)
    print(first, len(book.order))
    words = deque(["aa", "b"])
    short = min(words, key=len)
    words.append("")
    print(short, len(words))


if __name__ == "__main__":
    main()
