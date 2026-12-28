from dataclasses import dataclass, field

from typethon import inout


@dataclass
class Board:
    names: list[str]
    rank: dict[str, int] = field(default_factory=dict)

    def points(self, name: str) -> int:
        return self.rank.get(name, 0) + len(self.names)

    def settle(self: inout["Board"]) -> None:
        self.names.sort(key=lambda name: self.rank.get(name, 0) + len(self.names))

    def ordered(self: inout["Board"]) -> None:
        self.names.sort(key=lambda name: self.points(name))


def main() -> None:
    board = Board(["b", "a"])
    board.settle()
    board.ordered()
    print(board)


if __name__ == "__main__":
    main()
