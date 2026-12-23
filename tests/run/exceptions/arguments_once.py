class Item:
    def __init__(self, name: str) -> None:
        self.stored: str = name

    @property
    def name(self) -> str:
        print("name")
        return self.stored

    def __str__(self) -> str:
        print("shown")
        return self.stored


class Missing(Exception):
    def __init__(self, what: str, code: int) -> None:
        self.what: str = what
        self.code: int = code


def by_property(item: Item) -> None:
    raise Missing(item.name, 1)


def by_text(item: Item) -> None:
    raise Missing(f"no {item}", 2)


def main() -> None:
    item = Item("a")
    try:
        by_property(item)
    except Missing as e:
        print(e.what, e.code, e)
    try:
        by_text(item)
    except Missing as e:
        print(e.what, e.code, e)


if __name__ == "__main__":
    main()
