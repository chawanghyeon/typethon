class Item:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        if WATCHING:
            print("end", self.name, "beside", names())


class Prize:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global SHOP
        print("end", self.name)
        if SHOP is not None:
            SHOP.best = None


class Shop:
    def __init__(self) -> None:
        self.best: Prize | None = None


WATCHING = False
TABLE: list[Item] = []
SHOP: Shop | None = Shop()


def names() -> list[str]:
    return [item.name for item in TABLE]


def fill(first: str, second: str) -> None:
    global TABLE
    TABLE = [Item(first), Item(second)]


def alone(name: str) -> None:
    global TABLE
    TABLE = [Item(name)]


def swap_in(at: int, name: str) -> None:
    global TABLE
    TABLE[at] = Item(name)


def put(name: str) -> None:
    global SHOP
    assert SHOP is not None
    SHOP.best = Prize(name)


def main() -> None:
    global WATCHING
    fill("a", "b")
    WATCHING = True
    swap_in(0, "c")
    swap_in(-1, "d")
    WATCHING = False
    alone("e")
    WATCHING = True
    alone("f")
    WATCHING = False
    print(names())
    put("first")
    print("held", SHOP is not None and SHOP.best is not None)
    put("second")
    print("held", SHOP is not None and SHOP.best is not None)


if __name__ == "__main__":
    main()
