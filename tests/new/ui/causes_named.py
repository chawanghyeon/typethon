import copy
from typing import ClassVar


class Counter:
    count: ClassVar[int] = 0

    @classmethod
    def bump(cls) -> int:
        cls.count += 1
        return cls.count


class Special(Counter):
    pass


class Card:
    def __init__(self, name: str) -> None:
        self.name: str = name


def cards() -> list[Card]:
    return [Card("a")]


hooks = []


def half(x: float) -> float:
    return x / 2


def load() -> None:
    global hooks
    hooks.append(half)


def main() -> None:
    held = cards()
    it = iter(held)
    print(next(it).name)
    rows = [iter([1, 2])]
    text = open("a.txt")
    more = {"a": 1}
    print(dict(b=2, **more))
    taken = [cards()[0]]
    print("a".translate(str.maketrans("a")), taken[0].name, copy.copy([1]))
    load()
    print(Counter.bump())


if __name__ == "__main__":
    main()
