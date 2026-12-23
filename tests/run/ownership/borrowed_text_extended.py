def joined(title: str, words: list[str]) -> str:
    line = title
    for w in words:
        line += w
    return line


def shouted(title: str) -> str:
    line = title.upper()
    line += "x"
    return line


class Label:
    def __init__(self) -> None:
        self.text: str = "a"

    def marked(self) -> str:
        line = self.text
        line += "b"
        return line


def counted(sizes: list[tuple[str, int]]) -> int:
    total = sizes[0][1]
    total += 5
    return total + len(sizes)


def main() -> None:
    print(counted([("a", 2)]))
    print(joined("a", ["b"]), shouted("c"), Label().marked())


if __name__ == "__main__":
    main()
