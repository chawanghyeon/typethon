class Row:
    def __init__(self, name: str, tag: str | None) -> None:
        self.name: str = name
        self.tag: str | None = tag


def bare(row: Row) -> str:
    name = row.name
    name = name.removeprefix("-")
    return name


def tagged(row: Row) -> str:
    tag = row.tag
    if tag is None:
        tag = "none"
    return tag.upper()


def longest(names: list[str]) -> str:
    best = names[0]
    for name in names:
        if len(name) > len(best):
            best = name + "!"
    return best


def looked(table: dict[str, str], key: str) -> str:
    found = table.get(key)
    if found is None:
        found = key * 2
    return found


def main() -> None:
    rows = [Row("-a", None), Row("b", "t")]
    for row in rows:
        print(bare(row), tagged(row), row.name, row.tag)
    print(longest(["a", "bbb", "cc", "dddddd"]))
    table = {"x": "y"}
    print(looked(table, "x"), looked(table, "z"), table)


if __name__ == "__main__":
    main()
