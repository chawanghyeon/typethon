from dataclasses import dataclass
from typing import Self

from typethon import inout


def total(*nums: int) -> int:
    s = 0
    for n in nums:
        s += n
    return s


def joined(first: str, *rest: str, sep: str = ", ") -> str:
    parts = [first]
    for r in rest:
        parts.append(r)
    return sep.join(parts)


def scaled(*values: float, factor: float) -> list[float]:
    return [v * factor for v in values]


def keyed(name: str, *, upper: bool = False, times: int = 1) -> str:
    text = name.upper() if upper else name
    return text * times


@dataclass
class Bag:
    items: list[int]

    def add(self: inout[Self], *more: int) -> int:
        for m in more:
            self.items.append(m)
        return len(more)


def main() -> None:
    nums: tuple[int, ...] = (4, 5)
    print(total(), total(1), total(1, 2, 3), total(*nums), nums)
    print(joined("a"), joined("a", "b", "c"), joined("a", "b", sep="-"))
    print(scaled(1.5, 2.0, factor=2.0), scaled(factor=3.0))
    print(keyed("x"), keyed("x", upper=True), keyed("x", times=3, upper=True))
    bag = Bag([])
    print(bag.add(1, 2), bag.add(), bag.items)
    word = "w"
    print(joined(word, word, word), word)
    words: tuple[str, ...] = ("p", "q")
    print("+".join(words), joined("p", *words))


if __name__ == "__main__":
    main()
