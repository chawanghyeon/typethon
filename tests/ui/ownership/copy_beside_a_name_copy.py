from typing import Self

from typethon import inout


class Sheet:
    def __init__(self, rows: list[list[int]]) -> None:
        self.rows: list[list[int]] = rows

    def copy(self) -> list[list[int]]:
        out: list[list[int]] = []
        for row in self.rows:
            out.append(row)
        return out

    def widen(self: inout[Self], by: int) -> None:
        for row in self.rows:
            row.append(by)


def printed(sheets: list[dict[str, list[int]]], copy: int) -> list[dict[str, list[int]]]:
    pile: list[dict[str, list[int]]] = []
    for _ in range(copy):
        pile.append(sheets[0])
    return pile


def main() -> None:
    sheets = [{"rows": [1, 2]}, {"rows": [3]}]
    pile = printed(sheets, 3)
    print(len(pile), pile[2])
    print(len(printed(sheets, 0)), sheets)
    sheet = Sheet([[1], [2]])
    sheet.widen(4)
    print(sheet.copy())


if __name__ == "__main__":
    main()
