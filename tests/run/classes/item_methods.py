from __future__ import annotations

from typethon import inout


class Table:
    def __init__(self) -> None:
        self.keys: list[str] = []
        self.values: list[int] = []

    def __len__(self) -> int:
        return len(self.keys)

    def __getitem__(self, key: str) -> int:
        return self.values[self.keys.index(key)]

    def __setitem__(self: inout[Table], key: str, value: int) -> None:
        if key in self.keys:
            self.values[self.keys.index(key)] = value
            return
        self.keys.append(key)
        self.values.append(value)

    def __delitem__(self: inout[Table], key: str) -> None:
        i = self.keys.index(key)
        del self.keys[i]
        del self.values[i]


class Owner:
    def __init__(self) -> None:
        self.table: Table = Table()


def main() -> None:
    table = Table()
    table["a"] = 1
    table["b"] = 2
    table["a"] = table["b"] + 5
    print(table["a"], table["b"], len(table))
    del table["a"]
    print(len(table), table.keys)
    owner = Owner()
    owner.table["x"] = 3
    owner.table["y"] = owner.table["x"] * 2
    del owner.table["x"]
    print(owner.table.keys, owner.table["y"])
    try:
        del table["zz"]
    except ValueError as e:
        print("no", e)


if __name__ == "__main__":
    main()
