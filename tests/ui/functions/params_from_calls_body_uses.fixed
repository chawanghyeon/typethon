from typing import Self

from typethon import inout, own


class Shelf:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    def add(self: inout[Self], item: str) -> None:
        self.items.append(item)


SHELF = Shelf([])


def shout(text: str) -> str:
    return text.upper() + "!"


def total(values: list[int]) -> int:
    result = 0
    for v in values:
        result += v
    return result


def greet(name: str) -> str:
    return shout(name)


def forgotten(name: str, values: list[int]) -> str:
    return shout(text=name) + str(total(values))


def sum_all(numbers: list[int]) -> int:
    return total(numbers)


def remember(label: str) -> None:
    global SHELF
    SHELF.add(label)


def wrapped(name: str) -> str:
    return greet(name)


def main() -> None:
    print(greet("ann"))
    text = "bo" + "b"
    print(greet(text))
    print(text)
    print(sum_all([1, 2, 3]))
    nums = [4, 5]
    print(sum_all(nums))
    print(nums)
    remember("one" + "!")
    remember("two")
    print(SHELF.items)
    print(wrapped("cy"))


if __name__ == "__main__":
    main()
