from typing import Protocol

from typethon import own


class Named(Protocol):
    def name(self) -> str: ...


class Animal:
    def __init__(self, label: str) -> None:
        self.label: str = label

    def name(self) -> str:
        return self.label


class Dog(Animal):
    def name(self) -> str:
        return "dog " + self.label


class Table:
    def __init__(self, rows: own[list[str]]) -> None:
        self.rows: list[str] = rows
        self.pet: Dog = Dog("t" * 20)

    def __getitem__(self, i: int) -> str:
        return self.rows[i] + "!"


def text(x: str | None = None) -> None:
    print(x is None, x)


def either(x: str | int) -> None:
    if isinstance(x, str):
        print("text", x)
    else:
        print("int", x + 1)


def numbers(x: list[int] | None) -> None:
    print("none" if x is None else sum(x))


def animal(x: Animal | None) -> None:
    print("none" if x is None else x.name())


def plain(x: Animal) -> None:
    print(x.name())


def named(x: Named) -> None:
    print(x.name())


def number(x: int | None = None) -> None:
    print(x)


def names() -> list[str]:
    return ["a" * 30, "b" * 30]


def table() -> Table:
    return Table(["r" * 20])


def dogs() -> list[Dog]:
    return [Dog("x" * 20), Dog("y" * 20)]


def grid() -> dict[str, list[int]]:
    return {"k": [1, 2, 3]}


def pair() -> tuple[str, int]:
    return "p" * 20, 3


def main() -> None:
    text(names()[0])
    text(names()[1][2:5])
    text(names()[1][2])
    text(table()[0])
    text(table().rows[0])
    text(table().pet.label)
    text(pair()[0])
    either(names()[1])
    either(pair()[0])
    either(pair()[1])
    number(pair()[1])
    number(grid()["k"][2])
    numbers(grid()["k"])
    animal(dogs()[0])
    animal(table().pet)
    plain(dogs()[1])
    plain(table().pet)
    named(dogs()[1])
    named(table().pet)
    kept: str | None = names()[0]
    print(kept)
    both: list[str | None] = [names()[0], None]
    print(both)


if __name__ == "__main__":
    main()
