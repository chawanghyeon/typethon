class Buffer:
    def __init__(self) -> None:
        self.rows = []
        self.counts = {}

    def close(self) -> None:
        self.rows = None
        self.counts = None

    def add(self, row: int) -> None:
        if self.rows is not None:
            self.rows.append(row)

    def count(self, name: str) -> None:
        if self.counts is not None:
            self.counts[name] = len(name)

    def shown(self) -> str:
        return "closed" if self.rows is None else str(self.rows)


def main() -> None:
    buffer = Buffer()
    buffer.add(1)
    buffer.count("ab")
    print(buffer.shown())
    buffer.close()
    buffer.add(3)
    print(buffer.shown())


if __name__ == "__main__":
    main()
