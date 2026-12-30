from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Row:
    team: str
    won: int

    def key(self) -> tuple[int, str]:
        return -self.won, self.team

    def worth(self, each: int, more: int = 0) -> int:
        return self.won * each + more

    def win(self: inout[Self], n: int = 1) -> None:
        self.won += n

    def __str__(self) -> str:
        return f"<{self.team}>"


class Cup(Row):
    def __str__(self) -> str:
        return f"cup {self.team}"


def main() -> None:
    table = {"a": Row("a", 1), "b": Row("b", 3)}
    Row.win(table["a"], 5)
    r = Row("z", 9)
    Row.win(r)
    print(r, Row.worth(r, 2), Row.worth(r, 2, more=3), Row.worth(Row("q", 4), 3))
    print([Row.key(row) for row in table.values()], list(map(Row.key, table.values())))
    print([r.team for r in sorted(table.values(), key=Row.key)], min([r, Row("k", 0)], key=Row.key))
    print(Row.key(Cup("c", 2)))


if __name__ == "__main__":
    main()
