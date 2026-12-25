from dataclasses import dataclass


@dataclass
class Row:
    name: str
    size: int


class Table:
    def __init__(self) -> None:
        self.rows: list[Row] = [Row("a", 1), Row("b", 5)]
        self.groups: dict[str, list[Row]] = {"all": [Row("c", 7)]}

    def picked(self, limit: int, again: bool) -> list[Row]:
        found = [Row("first", 0)]
        if again:
            found = [r for r in self.rows if r.size > limit]
        return found

    def group(self, key: str) -> list[Row]:
        return self.groups.get(key, [])

    def largest(self) -> list[str]:
        rows = [Row("z", 9)]
        print(rows)
        rows = [r for r in self.rows if r.size > 2]
        return [r.name for r in rows]


def main() -> None:
    table = Table()
    print(table.picked(2, True), table.picked(2, False))
    print(table.group("all"), table.group("none"))
    print(table.largest())
    kept: dict[str, list[Row]] = {}
    for i in range(2):
        matching = [r for r in table.rows if r.size > i]
        kept[str(i)] = matching
    print(kept)


if __name__ == "__main__":
    main()
