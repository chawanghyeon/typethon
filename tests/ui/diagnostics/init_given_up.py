import inspect


class Db:
    def __init__(self, kind: str, name: str) -> None:
        if not inspect.isclass(kind):
            raise TypeError(name)
        self.name = name
        self.items: list[str] = []

    def add(self, item: str) -> int:
        self.items.append(item)
        return len(self.items)


def main() -> None:
    d = Db("int", "x")
    print(d.add("1"))


if __name__ == "__main__":
    main()
