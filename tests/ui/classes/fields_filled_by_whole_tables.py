class Board:
    def __init__(self, name):
        self.name = name
        self.flags = set()
        self.rows = []
        self.seen = {}
        self.names = set()
        self.costs = {}

    def note(self, cells):
        self.names.update(self.name + str(c) for c, _ in cells)
        self.rows.extend(c * 10 for c, _ in cells)
        self.costs |= {self.name: len(cells)}


def mark(board, cells):
    board.flags |= cells
    board.note(cells)
    board.rows += [0]
    board.rows.append(len(cells))
    for cell in cells:
        board.seen[cell] = board.name


def main() -> None:
    board = Board("b")
    mark(board, {(1, 2)})
    mark(board, {(2, 3), (2, 4)})
    print(sorted(board.flags), board.rows, sorted(board.seen.items()), sorted(board.names), board.costs)


if __name__ == "__main__":
    main()
