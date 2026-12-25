class Store:
    def __init__(self, root: str) -> None:
        self.root: str = root
        self.names: list[str] = self.read_names(root, 2)
        self.size: int = len(self.names)

    def read_names(self, root: str, count: int) -> list[str]:
        return [self.label(root, i) for i in range(count)]

    def label(self, root: str, i: int) -> str:
        return f"{root}/{i}"

    def show(self) -> str:
        return self.label(self.root, self.size)


class Fixed:
    def __init__(self) -> None:
        self.limit: int = self.pick(
            3,
        )
        self.name: str = "fixed"

    def pick(
        self,
        n: int,
    ) -> int:
        return n * 2


class Bound:
    def __init__(self) -> None:
        self.base: int = 1
        self.total: int = self.plus(2)
        self.last: int = 0

    def plus(self, n: int) -> int:
        return self.base + n


def main() -> None:
    store = Store("a")
    print(store.names, store.size, store.show())
    fixed = Fixed()
    print(fixed.limit, fixed.name, fixed.pick(1))
    print(Bound().total)


if __name__ == "__main__":
    main()
