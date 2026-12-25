class Cards:
    RANKS = "23456789TJQKA"

    def __init__(self, text: str) -> None:
        self.cards: list[int] = self.parse(text)
        self.count: int = len(self.cards)

    def parse(self, text: str) -> list[int]:
        return [self.rank(part) for part in text.split()]

    def rank(self, part: str) -> int:
        return self.RANKS.index(part)


class Loader:
    def __init__(self, path: str) -> None:
        self.data: list[str] = self.load(path)

    def load(self, path: str) -> list[str]:
        return path.split("/")


def main() -> None:
    print(Cards("2 A").cards, Cards("T").count, Loader("a/b").data)


if __name__ == "__main__":
    main()
