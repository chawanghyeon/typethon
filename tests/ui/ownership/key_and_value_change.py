class Board:
    def __init__(self) -> None:
        self.grid = [[0, 0, 0], [0, 0, 0]]
        self.step = 0

    def tick(self) -> int:
        self.step += 1
        return self.step

    def mark(self) -> None:
        self.grid[0][self.tick()] = self.tick()


def main() -> None:
    board = Board()
    board.mark()
    print(board.grid)


if __name__ == "__main__":
    main()
