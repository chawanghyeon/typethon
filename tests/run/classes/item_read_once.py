from typethon import borrow


class Rows:
    def __init__(self) -> None:
        self.rows: list[list[int]] = [[3, 1, 2], [9, 7]]

    def __getitem__(self, at: int) -> borrow[list[int]]:
        print("row", at)
        return self.rows[at]


class Names:
    def __init__(self) -> None:
        self.names: list[str] = ["", "bo"]

    def __getitem__(self, at: int) -> str:
        print("name", at)
        return self.names[at]


class Order:
    def __init__(self, sign: int) -> None:
        self.sign: int = sign

    def rank(self, n: int) -> int:
        return n * self.sign


class Orders:
    def __init__(self) -> None:
        self.up: Order = Order(1)

    @property
    def down(self) -> Order:
        print("down")
        return Order(-1)


def negative(n: int) -> int:
    return -n


def chosen(names: Names) -> None:
    print(names[0] or "nobody")
    print(names[1] or "nobody")
    print(names[0] or names[1] or "nobody")
    for i in range(2):
        match names[i]:
            case "ann":
                print("ann")
            case "bo":
                print("bo")
            case other:
                print("other", other)


def unpacked(rows: Rows) -> None:
    first, *rest = rows[0]
    print(first, rest)
    *most, last = rows[1]
    print(most, last)


def keyed(rows: Rows, orders: Orders) -> None:
    print(max(rows[0], key=negative), min(rows[0], key=negative))
    print(max(rows[1], key=negative, default=0))
    print(sorted([3, 1, 2], key=orders.down.rank), max([3, 1, 2], key=orders.down.rank))
    print(sorted([3, 1, 2], key=orders.up.rank))


def sorts() -> None:
    rows = Rows()
    rows[0].sort(key=negative)
    print(rows.rows)


def main() -> None:
    chosen(Names())
    unpacked(Rows())
    keyed(Rows(), Orders())
    sorts()


if __name__ == "__main__":
    main()
