from collections.abc import Iterator

from typethon import own


class Table:
    def __init__(self, rows: own[list[dict[str, int]]]) -> None:
        self.rows: list[dict[str, int]] = rows

    def __iter__(self) -> Iterator[dict[str, int]]:
        return iter(self.rows)

    def __len__(self) -> int:
        return len(self.rows)


class Doc:
    def __init__(self) -> None:
        self.tables: list[Table] = []

    def __iter__(self) -> Iterator[Table]:
        return iter(self.tables)


def main() -> None:
    t = Table([{"a": 1}])
    for r in t:
        print(r)
    d = Doc()
    d.tables.append(t)
    for x in d:
        print(len(x))


if __name__ == "__main__":
    main()
