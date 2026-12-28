class Prize:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global SHOP
        SHOP.best = None


class Shop:
    def __init__(self) -> None:
        self.best: Prize | None = None


SHOP = Shop()


def put(name: str) -> None:
    global SHOP
    SHOP.best = Prize(name)
    print(SHOP.best.name)


def main() -> None:
    put("first")


if __name__ == "__main__":
    main()
