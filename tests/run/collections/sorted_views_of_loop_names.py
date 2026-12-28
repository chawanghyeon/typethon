class Shelf:
    def __init__(self, name: str, n: int) -> None:
        self.name: str = name
        self.counts: dict[str, int] = {"b": n, "a": n + 1}


class Lost(Exception):
    def __init__(self, n: int) -> None:
        super().__init__("lost")
        self.counts: dict[str, int] = {"z": n, "y": n + 1}


def lose(n: int) -> None:
    raise Lost(n)


def main() -> None:
    shelves = [Shelf("x", 1), Shelf("y", 3)]
    print([sorted(s.counts.items()) for s in shelves])
    print([sorted(shelf.counts.values()) for shelf in shelves])
    for s in shelves:
        print(s.name, sorted(s.counts.items()), sorted(s.counts.values()))
    try:
        lose(5)
    except Lost as e:
        print(f"{sorted(e.counts.items())} {sorted(e.counts.values())}")
    print([shelf.counts for shelf in shelves])


if __name__ == "__main__":
    main()
