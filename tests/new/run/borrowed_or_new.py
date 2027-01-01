from typethon import inout


class Loud:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __del__(self) -> None:
        print("end", self.n)


def either(items: dict[str, Loud], flag: bool) -> int:
    item = items.get("a")
    if flag:
        item = Loud(5)
        kept = [item]
        print(len(kept))
        item = items.get("b")
    if item is None:
        item = Loud(6)
    return item.n


def loop(items: inout[dict[int, Loud]]) -> None:
    for i in range(3):
        item = items.get(i)
        if item is None:
            item = Loud(10 + i)
            items[i] = item
            item = None
        print(i, item is None)


def merged(items: inout[dict[int, Loud]], n: int) -> None:
    item = items.get(0)
    if item is None:
        item = Loud(20)
        if n > 1:
            item = Loud(21)
    print(item.n)


def main() -> None:
    first = {"a": Loud(1), "b": Loud(2)}
    print(either(first, False))
    print(either(first, True))
    del first["b"]
    print(either(first, True))
    table: dict[int, Loud] = {1: Loud(3)}
    loop(table)
    merged(table, 1)
    del table[0]
    merged(table, 1)
    table.clear()
    first.clear()


if __name__ == "__main__":
    main()
