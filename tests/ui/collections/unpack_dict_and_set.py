from collections.abc import Iterator

from typethon import own


class Deck:
    def __init__(self, cards: own[list[int]]) -> None:
        self.cards: list[int] = cards

    def __len__(self) -> int:
        return len(self.cards)

    def __getitem__(self, at: int) -> int:
        return self.cards[at] * 100

    def __iter__(self) -> Iterator[int]:
        yield from reversed(self.cards)


class Pages:
    def __init__(self, total: int) -> None:
        self.total: int = total

    def __iter__(self) -> Iterator[str]:
        for number in range(1, self.total + 1):
            yield f"p{number}"


def lowest(steps: dict[int, int]) -> int:
    first, *others = steps
    return first + len(others)


def newest(steps: dict[int, str]) -> int:
    *_, last = steps
    return last


def only(tags: set[str]) -> str:
    tag, *_ = tags
    return tag


def both(steps: dict[int, int]) -> int:
    low, high = steps
    return high - low


def top(deck: Deck) -> int:
    first, *others = deck
    return first + len(others)


def main() -> None:
    print(lowest({5: 0, 0: 7}), newest({0: "ground", 5: "five"}), only({"new"}), both({1: 2, 9: 3}))
    print(top(Deck([1, 2, 3])))
    cover, *inside = Pages(3)
    print(cover, inside)


if __name__ == "__main__":
    main()
