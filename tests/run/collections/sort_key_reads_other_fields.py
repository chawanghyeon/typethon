from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Row:
    name: str
    size: int


class Report:
    def __init__(self, text: str) -> None:
        self.text: str = text

    @property
    def rows(self) -> int:
        return self.text.count("\n") + 1


class Shelf:
    def __init__(self) -> None:
        self.rows: list[Row] = [Row("lamp", 3), Row("book", 1), Row("vase", 3), Row("ant", 3)]

    def tidy(self: inout["Shelf"]) -> None:
        self.rows.sort(key=lambda row: (row.size, row.name))


class Lender:
    def __init__(self) -> None:
        self.held: list[int] = [3, 1, 2]

    @property
    def numbers(self) -> borrow[list[int]]:
        print("asked")
        return self.held


@dataclass
class Board:
    names: list[str]
    rank: dict[str, int] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)

    def settle(self: inout["Board"]) -> None:
        self.names.sort(key=lambda name: (-self.rank.get(name, 0), name))

    def number(self: inout["Board"]) -> None:
        self.order = [i for i, _ in enumerate(self.names)]
        self.order.sort(key=lambda i: self.names[i][-1], reverse=True)


def main() -> None:
    shelf = Shelf()
    shelf.tidy()
    print([row.name for row in shelf.rows])
    shelf.rows.sort(key=lambda row: row.name, reverse=True)
    report = Report("\n".join(f"{row.name}:{row.size}" for row in shelf.rows))
    print(report.text.split("\n"), report.rows)
    lender = Lender()
    lender.numbers.sort(key=lambda n: -n)
    print(lender.held)
    board = Board(["dora", "abel", "carl", "bert"], {"carl": 5, "abel": 1, "bert": 5})
    board.settle()
    board.number()
    print(board)


if __name__ == "__main__":
    main()
