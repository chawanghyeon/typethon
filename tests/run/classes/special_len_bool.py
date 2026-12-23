class Bag:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __len__(self) -> int:
        return self.n


class Flag:
    def __init__(self, on: bool) -> None:
        self.on: bool = on

    def __bool__(self) -> bool:
        return self.on

    def __len__(self) -> int:
        return 5


class Broken:
    def __init__(self) -> None:
        self.n: int = -1

    def __len__(self) -> int:
        return self.n


def main() -> None:
    print(len(Bag(3)), bool(Bag(0)), bool(Bag(2)))
    if Bag(0):
        print("full")
    else:
        print("empty")
    while Flag(False):
        print("never")
    print(not Flag(False), bool(Flag(True)))
    try:
        print(len(Broken()))
    except ValueError as err:
        print("caught", err)


if __name__ == "__main__":
    main()
