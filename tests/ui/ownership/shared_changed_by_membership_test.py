LOG = ["first"]


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __eq__(self, other: object) -> bool:
        global LOG
        if not isinstance(other, Box):
            return NotImplemented
        LOG.clear()
        return self.n == other.n


def main() -> None:
    boxes = [Box(1), Box(2)]
    for line in LOG:
        print(Box(2) in boxes, line)


if __name__ == "__main__":
    main()
