from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple


@dataclass
class Dog:
    name: str


@dataclass
class Cat:
    name: str


class Colour(Enum):
    RED = "red"


class Point(NamedTuple):
    x: int
    y: int


def named() -> None:
    kinds = {"dog": Dog, "cat": Cat}
    for kind in ["cat", "dog"]:
        pet = kinds[kind]("Bo")
        print(kind, pet.name)


def coloured() -> None:
    kinds = {"colour": Colour}
    print(kinds["colour"]("red"))


def placed() -> None:
    kinds = {"point": Point}
    print(kinds["point"](1, 2).x)


def main() -> None:
    named()
    coloured()
    placed()


if __name__ == "__main__":
    main()
