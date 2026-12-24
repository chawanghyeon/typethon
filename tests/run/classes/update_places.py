from typing import Self

from typethon import inout


class Counter:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        return f"Counter({self.n})"

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self

    def __isub__(self: inout[Self], k: int) -> Self:
        if k > self.n:
            raise ValueError(f"{k} is more than {self.n}")
        self.n -= k
        return self


class Shop:
    def __init__(self) -> None:
        self.sold: Counter = Counter(0)

    def sell(self: inout[Self], k: int) -> None:
        self.sold += k


def index(i: int) -> int:
    print("index", i)
    return i


def main() -> None:
    c = Counter(1)
    c += 2
    c -= 1
    print(c)
    shop = Shop()
    shop.sold += 5
    shop.sell(3)
    print(shop.sold)
    row = [Counter(1), Counter(2)]
    row[index(1)] += 10
    row[-2] -= 1
    print(row)
    named = {"a": Counter(4)}
    named["a"] += c.n
    print(named)
    try:
        c -= 100
    except ValueError as e:
        print("ValueError", e, c)
    try:
        row[index(9)] += 1
    except IndexError as e:
        print("IndexError", e)
    try:
        named["b"] += 1
    except KeyError as e:
        print("KeyError", e, len(named))


if __name__ == "__main__":
    main()
