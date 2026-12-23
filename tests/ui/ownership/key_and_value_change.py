from typethon import inout
from typing import Self
class Board:
    def __init__(self) -> None:
        self.grid: list[list[int]] = [[0, 0, 0], [0, 0, 0]]
        self.step: int = 0

    def tick(self: inout[Self]) -> int:
        self.step += 1
        return self.step

    def mark(self: inout[Self]) -> None:
        self.grid[0][self.tick()] = self.tick()


def main() -> None:
    board = Board()
    board.mark()
    print(board.grid)


if __name__ == "__main__":
    main()
