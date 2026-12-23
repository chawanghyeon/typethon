from typing import Self

from typethon import inout


class Table:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.held: dict[int, int] = {}
        self.top: int = 0

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        print("set", self.name, key, value)
        self.held[key] = value

    @property
    def best(self) -> int:
        return self.top

    @best.setter
    def best(self: inout[Self], value: int) -> None:
        print("best", self.name, value)
        self.top = value

    def tick(self: inout[Self]) -> int:
        self.top += 1
        return self.top


def shown(name: str, value: int) -> int:
    print(name, value)
    return value


def main() -> None:
    tables = [Table("a"), Table("b")]
    tables[shown("index", 1)][shown("key", 5)] = shown("value", 7)
    tables[shown("index", 0)].best = shown("value", 3)
    table = Table("c")
    table[table.tick()] = 4
    table[shown("key", 9)] = table.tick()
    print(tables[1].held, tables[0].best, table.held)


if __name__ == "__main__":
    main()
