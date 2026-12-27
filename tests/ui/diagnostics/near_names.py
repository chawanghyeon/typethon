from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple


class Color(Enum):
    GREEN = "green"
    PURPLE = "purple"


class Point(NamedTuple):
    width: int
    height: int


@dataclass
class Basket:
    prices: list[int]
    discount: int

    def total(self) -> int:
        return sum(self.prices) - discount

    def shown(self) -> str:
        return f"total {self.total()}"

    def twice(self) -> int:
        return 2 * total()


def long_words(text: str, least: int) -> list[str]:
    found = []
    for word in text.split():
        if len(word) >= least:
            found.apend(word)
    return found


def area(point: Pont) -> int:
    return point.width * point.heigth


def main() -> None:
    basket = Basket([5, 7, 9], 2)
    wanted = Color.PURPEL
    words = long_words("the quick brown fox jumped", 5)
    pritn(words, wanted.value)
    print(basket.shwon(), basket.prcies, basket.twice())
    print(area(Point(2, 3)), len(wrods))


if __name__ == "__main__":
    main()
