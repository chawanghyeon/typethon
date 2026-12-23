from dataclasses import dataclass

from typethon import inout


@dataclass
class Box:
    label: str
    items: list[str]


def total(prices, count):
    return sum(prices) * count


def shout(text):
    return text.upper() + "!"


def first_word(sentence):
    return shout(sentence.split(" ")[0])


def describe(box):
    return box.label + ": " + ", ".join(box.items)


def add(box: inout[Box], item):
    box.items.append(item)


def lookup(table, key):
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
