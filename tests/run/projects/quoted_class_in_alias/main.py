from dataclasses import dataclass

from store import LEVEL, Pairs, last, pairs, rows


@dataclass
class Item:
    price: float


def total(given: Pairs) -> int:
    return sum(item.size for _, item in given)


def main() -> None:
    print(rows("pen"), Item(1.5))
    made = pairs(["a", "b", "c"])
    print(made[2], total(made), last(2), last(0), LEVEL)


if __name__ == "__main__":
    main()
