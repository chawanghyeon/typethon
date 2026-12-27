class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        print("open", name)

    def __del__(self) -> None:
        print("del", self.name)


class Shelf:
    def __init__(self, names: list[str]) -> None:
        self.rows: dict[str, Guard] = {name: Guard(name) for name in names}


def local() -> None:
    rows = {1: Guard("a"), 2: Guard("b"), 3: Guard("c")}
    print("held", len(rows))


def main() -> None:
    local()
    shelf = Shelf(["d", "e", "f"])
    del shelf.rows["e"]
    shelf.rows["e"] = Guard("e again")
    shelf.rows.clear()
    print("cleared", len(shelf.rows))
    shelf.rows["g"] = Guard("g")
    shelf.rows["h"] = Guard("h")
    shelf.rows = {"i": Guard("i"), "j": Guard("j")}
    print("end")


if __name__ == "__main__":
    main()
