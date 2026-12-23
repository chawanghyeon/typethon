from dataclasses import dataclass

from typethon import inout


@dataclass
class Box:
    label: str
    items: list[str]


def total(prices: list[int], count: int) -> int:
    return sum(prices) * count


def shout(text: str) -> str:
    return text.upper() + "!"


def first_word(sentence: str) -> str:
    return shout(sentence.split(" ")[0])


def describe(box: Box) -> str:
    return box.label + ": " + ", ".join(box.items)


def add(box: inout[Box], item: str) -> None:
    box.items.append(item)


def lookup(table: dict[str, str], key: str) -> str:
    if key in table:
        return table[key]
    return "none"


fruit = {"apple": "red", "plum": "purple"}


def main() -> None:
    print(total([1, 2, 3], 2))
    print(shout("hello"))
    print(first_word("good morning"))
    box = Box("tools", ["saw"])
    add(box, "hammer")
    add(box, "drill")
    print(describe(box))
    print(lookup(fruit, "plum"), lookup(fruit, "kiwi"))


if __name__ == "__main__":
    main()
